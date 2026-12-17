#!/usr/bin/env python3
"""Runner-only HTTPS ZIP retrieval with bounded Filebin cookie-session support.

Never log cookie values, signed redirect URLs, response bodies, or proprietary data.
"""
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit
import zipfile

from validate_archive import validate


class ArchiveDownloadError(RuntimeError):
    pass


def curl_fetch(url, output, cookies, referer=''):
    command = [
        'curl', '--fail', '--location', '--retry', '3', '--connect-timeout', '30',
        '--max-time', '1800', '--proto', '=https', '--proto-redir', '=https',
        '--silent', '--show-error', '--user-agent',
        'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36',
        '--cookie', str(cookies), '--cookie-jar', str(cookies),
        '--output', str(output), '--write-out', '%{http_code}\n%{content_type}\n%{size_download}\n',
    ]
    if referer:
        command.extend(['--referer', referer])
    command.extend(['--url', url])
    result = subprocess.run(command, capture_output=True, text=True)
    fields = result.stdout.splitlines()
    # Only safe metadata is retained: do not store response headers or curl stderr,
    # which can contain cookies, request credentials or signed redirect URLs.
    return {'curl_exit': result.returncode,
            'http_status': int(fields[0]) if fields and fields[0].isdigit() else None,
            'content_type': fields[1][:120] if len(fields) > 1 else '',
            'bytes_received': output.stat().st_size if output.is_file() else 0}


def kind(path):
    if zipfile.is_zipfile(path):
        return 'zip'
    with path.open('rb') as stream:
        sample = stream.read(65536)
    if sample.lower().lstrip().startswith((b'<!doctype html', b'<html')):
        return 'html'
    if sample.startswith(b'Rar!\x1a\x07\x00') or sample.startswith(b'Rar!\x1a\x07\x01\x00'):
        return 'rar'
    return 'non-archive'


class DriveConfirmationParser(HTMLParser):
    """Extract only Google Drive's hidden download-confirmation form fields."""
    def __init__(self):
        super().__init__()
        self.action = ''
        self.fields = {}
        self.in_download_form = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == 'form' and attrs.get('id') == 'download-form':
            self.action = attrs.get('action', '')
            self.in_download_form = True
        elif tag.lower() == 'input' and self.in_download_form and attrs.get('type', '').lower() == 'hidden':
            name = attrs.get('name', '')
            if name in ('id', 'export', 'confirm', 'uuid'):
                self.fields[name] = attrs.get('value', '')

    def handle_endtag(self, tag):
        if tag.lower() == 'form':
            self.in_download_form = False


def drive_confirmation_url(page, original_url):
    parser = DriveConfirmationParser()
    parser.feed(page.read_text(errors='replace'))
    initial = urlsplit(original_url)
    initial_query = dict(parse_qsl(initial.query, keep_blank_values=True))
    expected_id = initial_query.get('id', '')
    if not expected_id or parser.fields.get('id') != expected_id:
        return ''
    if parser.fields.get('export') != 'download' or not parser.fields.get('confirm'):
        return ''
    target = urljoin(original_url, parser.action)
    parsed_target = urlsplit(target)
    if parsed_target.scheme != 'https' or parsed_target.hostname not in ('drive.google.com', 'drive.usercontent.google.com'):
        return ''
    query = dict(parse_qsl(parsed_target.query, keep_blank_values=True))
    query.update(parser.fields)
    return parsed_target._replace(query=urlencode(query)).geturl()


class MediaFireButtonParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.href = ''

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == 'a' and attrs.get('id') == 'downloadButton':
            self.href = attrs.get('href', '')


def mediafire_direct_url(page):
    parser = MediaFireButtonParser()
    parser.feed(page.read_text(errors='replace'))
    if not parser.href:
        return ''
    from urllib.parse import urljoin
    resolved = urljoin('https://www.mediafire.com/', parser.href)
    parsed = urlsplit(resolved)
    if parsed.scheme != 'https' or not re.fullmatch(r'download[0-9]+\.mediafire\.com', parsed.hostname or '', re.I):
        return ''
    return resolved


def filebin_confirmation(path, cookies):
    with path.open('rb') as stream:
        sample = stream.read(65536).lower()
    # Only retry Filebin's own documented warning page with a cookie received
    # from the service, not arbitrary HTML, login pages, CAPTCHAs or error pages.
    if b'proceed to download' not in sample or b'heads up!' not in sample:
        return False
    for line in cookies.read_text(errors='replace').splitlines():
        if line.startswith('#HttpOnly_'):
            line = line[len('#HttpOnly_'):]
        elif line.startswith('#'):
            continue
        fields = line.split('\t')
        if len(fields) >= 7 and fields[0].lstrip('.') == 'filebin.net' and fields[5] == 'verified' and fields[6]:
            return True
    return False


def download(url, expected_sha256='', output=Path('work/Ravenfield.zip'), report_path=Path('logs/archive-download.json')):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname:
        raise ArchiveDownloadError('Archive URL must be an absolute HTTPS URL.')
    if expected_sha256 and not re.fullmatch(r'[a-fA-F0-9]{64}', expected_sha256):
        raise ArchiveDownloadError('Expected archive SHA-256 must contain exactly 64 hexadecimal characters.')
    output, report_path = Path(output), Path(report_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {'attempts': [], 'validated': False}
    request_url = url
    if parsed.hostname.lower() in ('mediafire.com', 'www.mediafire.com') and parsed.query.lower() == 'action=check':
        request_url = parsed._replace(query='').geturl()
    try:
        with tempfile.TemporaryDirectory(prefix='rf-archive-cookies-') as directory:
            cookies = Path(directory) / 'cookies.txt'
            cookies.touch(mode=0o600)
            for attempt in range(2):
                if parsed.hostname.lower() in ('mediafire.com', 'www.mediafire.com'):
                    metadata = curl_fetch(request_url, output, cookies, referer='https://www.mediafire.com/')
                else:
                    metadata = curl_fetch(request_url, output, cookies)
                report['attempts'].append(metadata)
                if metadata['curl_exit'] != 0:
                    status = metadata['http_status']
                    hint = ' The URL may be expired or the file removed.' if status in (404, 410) else ''
                    raise ArchiveDownloadError(f"Archive transfer failed: curl exit {metadata['curl_exit']}, HTTP {status}.{hint}")
                if not output.is_file():
                    raise ArchiveDownloadError('Archive transfer produced no file.')
                metadata['kind'] = kind(output)
                if metadata['kind'] == 'html' and parsed.hostname.lower() in ('mediafire.com', 'www.mediafire.com'):
                    direct_url = mediafire_direct_url(output)
                    if direct_url:
                        print('::notice::Resolved the MediaFire file page to its current direct download link; the signed URL is not logged.')
                        metadata = curl_fetch(direct_url, output, cookies, referer=request_url)
                        report['attempts'].append(metadata)
                        metadata['kind'] = kind(output) if output.is_file() else 'missing'
                if metadata['kind'] in ('zip', 'rar'):
                    break
                if attempt == 0 and parsed.hostname.lower() in ('drive.google.com', 'drive.usercontent.google.com') and metadata['kind'] == 'html':
                    confirmation_url = drive_confirmation_url(output, request_url)
                    if confirmation_url:
                        print('::notice::Google Drive returned a large-file confirmation page; retrying its validated confirmation form without logging its token.')
                        metadata = curl_fetch(confirmation_url, output, cookies, referer=request_url)
                        report['attempts'].append(metadata)
                        metadata['kind'] = kind(output) if output.is_file() else 'missing'
                if metadata['kind'] in ('zip', 'rar'):
                    break
                if attempt == 0 and parsed.hostname.lower() == 'filebin.net' and metadata['kind'] == 'html' and filebin_confirmation(output, cookies):
                    print('::notice::Filebin returned its download-confirmation page; retrying once with the cookie supplied by Filebin.')
                    continue
                raise ArchiveDownloadError(
                    f"Archive endpoint returned {metadata['kind']} data ({metadata['bytes_received']} bytes), not a readable ZIP or RAR (non-zip input). "
                    'No extraction was attempted. Supply a valid direct HTTPS archive URL.')
        if expected_sha256:
            with output.open('rb') as stream:
                actual = hashlib.file_digest(stream, 'sha256').hexdigest()
            if actual.lower() != expected_sha256.lower():
                raise ArchiveDownloadError('Archive SHA-256 mismatch; refusing extraction.')
        else:
            print('::warning::Archive has no expected SHA-256; only format and path-safety checks can be performed.')
        try:
            validate(output)
        except (ValueError, OSError, zipfile.BadZipFile) as error:
            raise ArchiveDownloadError('Archive rejected before extraction: ' + str(error)) from error
        report['validated'] = True
        print(f"::notice::Archive {metadata['kind'].upper()} validation passed ({output.stat().st_size} bytes); safe to proceed to 7z extraction.")
        return report
    except (ArchiveDownloadError, OSError) as error:
        report['error'] = str(error)
        raise
    finally:
        report_path.write_text(json.dumps(report, indent=2) + '\n')


def main():
    try:
        download(os.environ.get('ARCHIVE_URL', ''), os.environ.get('ARCHIVE_SHA256', ''))
    except (ArchiveDownloadError, OSError) as error:
        message = str(error).replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print('::error::' + message)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

"""Start the final iPhone replay comparison for one frozen candidate and B1."""

import argparse
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
import json
from pathlib import Path
import socket
import subprocess
import sys

from cryptography import x509

from baseline import sha256
from make_preview_tls import write_certificates

ROOT = Path(__file__).resolve().parent
FINAL = ROOT / 'runs/final-selection'
PREVIEW = ROOT / 'runs/final-preview'


def address_on_lan():
    script = ("Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.IPv4Address } | "
              "Sort-Object @{Expression={if ($_.InterfaceAlias -match 'Wi-Fi|Wireless') {0} else {1}}} | "
              "ForEach-Object { $_.IPv4Address.IPAddress } | Select-Object -First 1")
    result = subprocess.check_output(['powershell.exe', '-NoProfile', '-Command', script], text=True).strip()
    if not result:
        raise ValueError('No LAN address found. Supply --address with the laptop Wi-Fi address.')
    return ip_address(result)


def certificates(address):
    for folder in sorted(PREVIEW.glob('tls-*'), reverse=True):
        leaf = x509.load_pem_x509_certificate((folder / 'server.pem').read_bytes())
        names = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        if (address in names.get_values_for_type(x509.IPAddress)
                and leaf.not_valid_after_utc > datetime.now(timezone.utc) + timedelta(hours=2)):
            return folder
    folder = PREVIEW / ('tls-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    write_certificates(address, folder)
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', choices=('n-01', 'a-01'))
    parser.add_argument('--address', type=ip_address)
    parser.add_argument('--port', type=int, default=8446)
    parser.add_argument('--certificate-port', type=int, default=8081)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    try:
        selection = json.loads((FINAL / 'selection.json').read_text(encoding='utf-8'))
        candidate = next(row for row in selection['candidates'] if row['session'] == args.candidate)
        baseline = json.loads((ROOT / 'b1-manifest.json').read_text(encoding='utf-8'))
        reference = ROOT / 'checkpoints/fastdvdnet'
        model = ROOT / candidate['upstream']
        for directory, expected in ((reference, baseline['fastdvdnet_files_sha256']), (model, candidate['files_sha256'])):
            for name, checksum in expected.items():
                if sha256(directory / name) != checksum:
                    raise ValueError(f'Selected model file changed: {name}')
        replay = ROOT / 'data/development-replay.mp4'
        if sha256(replay) != baseline['development_replay_sha256']:
            raise ValueError('The replay differs from the pinned development MP4')
        if not 1 <= args.port <= 65535 or not 1 <= args.certificate_port <= 65535 or args.port == args.certificate_port:
            raise ValueError('Choose two distinct valid TCP ports')
        address = args.address or address_on_lan()
        PREVIEW.mkdir(exist_ok=True)
        certificate = certificates(address)
        print(f'Certificate download: http://{address}:{args.certificate_port}/preview-ca.cer', flush=True)
        print(f'iPhone replay page: https://{address}:{args.port}', flush=True)
        print(f'Comparison: B1 versus {args.candidate}; 5 pairs, 30 fps, VP8, 10-second warm-up and 60-second scored interval.', flush=True)
        if args.prepare_only:
            print('Model hashes, pinned replay, and HTTPS certificates verified. Server has not started.')
            return 0
        for port in (args.port, args.certificate_port):
            with socket.socket() as probe:
                probe.bind((str(address), port))
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        events = PREVIEW / args.candidate / stamp / 'events.jsonl'
        # Run the same service and transport path for both members of each pair.
        command = [sys.executable, '-B', str(ROOT / 'server.py'), '--host', str(address), '--port', str(args.port),
                   '--configuration', selection['configuration'], '--upstream', str(model),
                   '--reference-upstream', str(reference), '--candidate-label', args.candidate,
                   '--paired-replay', '--required-pairs', '5', '--replay-file', str(replay),
                   '--output-fps', '30', '--codec', 'VP8', '--warmup', '200',
                   '--cert', str(certificate / 'server.pem'), '--key', str(certificate / 'server-key.pem'),
                   '--ca-certificate', str(certificate / 'public/preview-ca.cer'),
                   '--ca-download-port', str(args.certificate_port), '--events', str(events),
                   '--log-file', str(events.parent / 'server.log')]
        print('Starting the preview. Open the iPhone links after the HTTPS server reports it is listening.', flush=True)
        return subprocess.run(command, cwd=ROOT).returncode
    except (OSError, ValueError, KeyError, StopIteration, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())

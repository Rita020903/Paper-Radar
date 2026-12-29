"""Start Paper Radar with the Python standard library."""
import argparse
import os
import sys
from pathlib import Path


def main():
    if sys.version_info < (3, 10):
        sys.exit("Paper Radar requires Python 3.10 or newer.")
    # Some framework builds on macOS ship without an OpenSSL CA bundle.
    # Prefer user settings, otherwise use the OS bundle when Python has none.
    if sys.platform == "darwin" and not {"SSL_CERT_DIR", "SSL_CERT_FILE"} & os.environ.keys():
        import ssl
        paths = ssl.get_default_verify_paths()
        if not paths.cafile and not paths.capath and Path("/etc/ssl/cert.pem").is_file():
            os.environ["SSL_CERT_FILE"] = "/etc/ssl/cert.pem"
    from radar.server import RadarServer
    parser = argparse.ArgumentParser(description="Paper Radar · local research library")
    parser.add_argument("--port", type=int, default=8731, help="localhost port (default 8731)")
    parser.add_argument("--data", type=Path, default=Path(os.environ.get(
        "RADAR_DATA", Path(__file__).resolve().parent / ".radar")), help="private SQLite directory")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535.")
    try:
        server = RadarServer(args.port, args.data)
    except OSError as exc:
        sys.exit(f"Cannot start: {exc}. Try --port 8732 or --data <directory>.")
    with server:
        print(f"Paper Radar   http://127.0.0.1:{server.server_port}   Ctrl+C to stop", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

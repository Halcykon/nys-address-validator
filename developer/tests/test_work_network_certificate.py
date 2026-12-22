"""Downloads must work on a work network that checks HTTPS with its own certificate.

Such networks often use a certificate without an "Authority Key Identifier".
Python 3.13 and later refuse it with the default context ("SSL: CERTIFICATE_VERIFY_FAILED
... Missing Authority Key Identifier"). Our downloads must accept it but still refuse
a certificate from an unknown issuer.
"""
import datetime
import http.server
import ssl
import sys
import threading
from pathlib import Path

import pytest

x509 = pytest.importorskip("cryptography.x509")
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "program"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "portable"))
import launcher  # noqa: E402
import update_tool  # noqa: E402


def _cert(subject, issuer, key, issuer_key, ca):
    now = datetime.datetime.now(datetime.timezone.utc)
    b = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1))
         .not_valid_after(now + datetime.timedelta(days=30))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    if ca:
        b = b.add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
    else:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
    # Like many work-network certificates: no Authority Key Identifier.
    return b.sign(issuer_key, hashes.SHA256())


def _name(cn):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


@pytest.fixture
def work_network(tmp_path):
    """An HTTPS server whose certificate has no Authority Key Identifier."""
    ca_key, leaf_key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    ca = _cert(_name("Work Network CA"), _name("Work Network CA"), ca_key, ca_key, True)
    leaf = _cert(_name("localhost"), ca.subject, leaf_key, ca_key, False)
    pem = lambda c: c.public_bytes(serialization.Encoding.PEM)  # noqa: E731
    (tmp_path / "ca.pem").write_bytes(pem(ca))
    (tmp_path / "leaf.pem").write_bytes(pem(leaf) + leaf_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "5")
            self.end_headers()
            self.wfile.write(b"hello")

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("localhost", 0), Handler)
    sctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    sctx.load_cert_chain(tmp_path / "leaf.pem")
    srv.socket = sctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"https://localhost:{srv.server_address[1]}/x", tmp_path / "ca.pem"
    srv.shutdown()


@pytest.mark.parametrize("module", [update_tool, launcher])
def test_accepts_work_network_certificate(work_network, module, monkeypatch):
    url, ca_file = work_network
    real = ssl.create_default_context
    # Trust the test CA, as Windows trusts the work network's CA.
    monkeypatch.setattr(ssl, "create_default_context", lambda *a, **k: real(cafile=str(ca_file)))
    with module.urllib.request.urlopen(url, context=module.https_context(), timeout=10) as r:
        assert r.read() == b"hello"


@pytest.mark.parametrize("module", [update_tool, launcher])
def test_still_refuses_unknown_issuer(work_network, module):
    url, _ = work_network
    with pytest.raises(Exception, match="CERTIFICATE_VERIFY_FAILED"):
        module.urllib.request.urlopen(url, context=module.https_context(), timeout=10)


@pytest.mark.skipif(not hasattr(ssl, "VERIFY_X509_STRICT") or sys.version_info < (3, 13),
                    reason="only Python 3.13 and later turn on the strict rules")
def test_default_context_refuses_it(work_network):
    """The error that Frank saw, so that the test above proves the fix."""
    url, ca_file = work_network
    import urllib.request
    with pytest.raises(Exception, match="Authority Key Identifier"):
        urllib.request.urlopen(url, context=ssl.create_default_context(cafile=str(ca_file)), timeout=10)


@pytest.mark.parametrize("module", [update_tool, launcher])
def test_downloads_use_the_relaxed_context(work_network, module, monkeypatch):
    """A plain urlopen() (as in download()) uses the opener that the module installs."""
    url, ca_file = work_network
    real = ssl.create_default_context
    monkeypatch.setattr(ssl, "create_default_context", lambda *a, **k: real(cafile=str(ca_file)))
    module.use_https_context()
    try:
        with module.urllib.request.urlopen(url, timeout=10) as r:
            assert r.read() == b"hello"
        if module is update_tool:
            dest = ca_file.parent / "out.bin"
            update_tool.download(url, dest)
            assert dest.read_bytes() == b"hello"
    finally:
        monkeypatch.undo()
        module.use_https_context()

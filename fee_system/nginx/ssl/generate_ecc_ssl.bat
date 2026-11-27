@echo off
setlocal
echo =======================================================================
echo Generating Elliptic Curve Cryptography (ECC P-256) SSL Key and Certificate
echo Govt. Islamia Graduate College, Civil Lines, Lahore
echo =======================================================================

cd /d "%~dp0"
python -c "
import os, ipaddress
from pathlib import Path
from datetime import datetime, timedelta, timezone
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

private_key = ec.generate_private_key(ec.SECP256R1())
key_pem = private_key.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.TraditionalOpenSSL,
    encryption_algorithm=serialization.NoEncryption()
)

subject = issuer = x509.Name([
    x509.NameAttribute(NameOID.COUNTRY_NAME, 'PK'),
    x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, 'Punjab'),
    x509.NameAttribute(NameOID.LOCALITY_NAME, 'Lahore'),
    x509.NameAttribute(NameOID.ORGANIZATION_NAME, 'Govt. Islamia Graduate College, Civil Lines, Lahore'),
    x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, 'BS Department Fee Portal'),
    x509.NameAttribute(NameOID.COMMON_NAME, 'gigccl.edu.pk'),
])

now = datetime.now(timezone.utc)
cert = (
    x509.CertificateBuilder()
    .subject_name(subject)
    .issuer_name(issuer)
    .public_key(private_key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - timedelta(days=1))
    .not_valid_after(now + timedelta(days=3650))
    .add_extension(
        x509.SubjectAlternativeName([
            x509.DNSName('localhost'),
            x509.DNSName('gigccl.edu.pk'),
            x509.DNSName('*.gigccl.edu.pk'),
            x509.IPAddress(ipaddress.ip_address('127.0.0.1')),
        ]),
        critical=False,
    )
    .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
    .sign(private_key, hashes.SHA256())
)

cert_pem = cert.public_bytes(serialization.Encoding.PEM)

Path('ecc_server.key').write_bytes(key_pem)
Path('ecc_server.crt').write_bytes(cert_pem)
print('ECC SSL Certificate files generated successfully.')
"
pause

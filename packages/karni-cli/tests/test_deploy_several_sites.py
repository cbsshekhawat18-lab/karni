"""Several sites on one server: ``deploy/deploy.sh`` with ``CERTS=certbot``.

The stand-in server of ``test_make_deploy_systemd`` (temporary folders for the site, systemd
and nginx, small stand-ins on ``PATH`` that log what they were asked), with ``certbot`` and
``getent`` added: certbot writes a certificate where Let's Encrypt keeps one unless the test
makes it fail, and getent answers from ``FAKE_DNS``. So the server's address with its own
certificate, the move to the domain once it points there, a second site beside the first,
and the refusals (a port or a Redis database taken, port 80 taken) run without a server.
"""

# The stand-in server's fixtures come from test_make_deploy_systemd, as parameters.
# ruff: noqa: F811
from __future__ import annotations

import os
from pathlib import Path

import pytest

from .test_make_deploy_systemd import Server, first_deploy, made, project, server  # noqa: F401

IP = "203.0.113.10"

_CERTBOT = """#!/bin/sh
echo "certbot $*" >> "$FAKE_LOG"
name=""
prev=""
for arg in "$@"; do
  [ "$prev" = "--cert-name" ] && name="$arg"
  prev="$arg"
done
case "$name" in
  "${FAKE_CERTBOT_FAIL:-^none^}"*) echo "Challenge failed for $name" >&2; exit 1 ;;
esac
mkdir -p "$DEPLOY_LETSENCRYPT/live/$name"
echo certificate > "$DEPLOY_LETSENCRYPT/live/$name/fullchain.pem"
echo key > "$DEPLOY_LETSENCRYPT/live/$name/privkey.pem"
"""

_GETENT = """#!/bin/sh
# getent ahostsv4 <name>: the address FAKE_DNS ("name=address ...") gives the name.
for pair in ${FAKE_DNS:-}; do
  if [ "${pair%%=*}" = "$2" ]; then
    printf '%s STREAM %s\\n' "${pair#*=}" "$2"
    exit 0
  fi
done
exit 2
"""


@pytest.fixture
def vps(server: Server) -> Server:
    """The stand-in server with certbot: the site's certificates come from Let's Encrypt."""
    bin_dir = Path(server.env["PATH"].split(os.pathsep)[0])
    for name, text in (("certbot", _CERTBOT), ("getent", _GETENT)):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    place = server.root.parent
    live = place / "letsencrypt" / "live"
    server.env.update(
        {
            "DEPLOY_CERTS": "certbot",
            "DEPLOY_LETSENCRYPT": str(place / "letsencrypt"),
            "DEPLOY_CERT": str(live / "clinic.example.com" / "fullchain.pem"),
            "DEPLOY_CERT_KEY": str(live / "clinic.example.com" / "privkey.pem"),
            "DEPLOY_ACME_ROOT": str(place / "acme"),
            "DEPLOY_IP": IP,
        }
    )
    return server


def _second(server: Server, **extra: str) -> dict[str, str]:
    """The values of a second site, garden_club, on the same server."""
    place = server.root.parent
    live = place / "letsencrypt" / "live" / "garden.example.net"
    return {
        "DEPLOY_APP": "garden_club",
        "DEPLOY_DOMAIN": "garden.example.net",
        "DEPLOY_ROOT": str(place / "srv-garden"),
        "DEPLOY_CERT": str(live / "fullchain.pem"),
        "DEPLOY_CERT_KEY": str(live / "privkey.pem"),
        **extra,
    }


def _sites(server: Server) -> list[str]:
    return (server.root.parent / "karni-sites").read_text().splitlines()


def _certbot(server: Server) -> list[str]:
    return [call for call in server.calls() if call.startswith("certbot ")]


def test_a_site_answers_at_the_server_address_until_its_domain_points_there(vps: Server) -> None:
    result = vps.run()
    assert result.returncode == 0, result.stderr + result.stdout
    assert result.stdout.rstrip().endswith(f"https://{IP}:8441/")
    assert "do not point to 203.0.113.10 yet" in result.stdout
    (ip_cert,) = _certbot(vps)
    acme = str(vps.root.parent / "acme")
    assert f"certonly --webroot -w {acme} --cert-name ip-203-0-113-10" in ip_cert
    assert f"--ip-address {IP} --preferred-profile shortlived" in ip_cert
    assert "--deploy-hook systemctl reload nginx" in ip_cert
    shared80 = vps.nginx / "sites-available" / "karni-acme.conf"
    assert "listen 80 default_server;" in shared80.read_text()
    assert f"root {acme};" in shared80.read_text()
    assert (vps.nginx / "sites-enabled" / "karni-acme.conf").is_symlink()
    vhost = (vps.nginx / "sites-available" / "clinic_hours.conf").read_text()
    assert "    listen 8441 ssl;\n" in vhost and f"    server_name {IP};\n" in vhost
    assert "live/ip-203-0-113-10/fullchain.pem;" in vhost
    assert "listen 443" not in vhost and "return 301" not in vhost, "no domain server yet"
    address = (vps.root / "shared" / "address.env").read_text()
    assert f"\nALLOWED_HOSTS=clinic.example.com,{IP}\n" in address
    assert f"\nCSRF_TRUSTED_ORIGINS=https://clinic.example.com,https://{IP}:8441\n" in address
    web = (vps.systemd / "clinic_hours-web.service").read_text()
    assert f"EnvironmentFile=-{vps.root}/shared/address.env" in web
    assert _sites(vps) == [f"clinic_hours {vps.root} {IP} 8441 0"]


def test_once_the_domain_points_there_it_is_served_and_the_address_sends_to_it(
    vps: Server,
) -> None:
    assert vps.run().returncode == 0
    vps.clear()
    moved = vps.run(FAKE_DNS=f"clinic.example.com={IP}")
    assert moved.returncode == 0, moved.stderr + moved.stdout
    assert moved.stdout.rstrip().endswith("https://clinic.example.com/")
    (domain,) = _certbot(vps)
    assert "--cert-name clinic.example.com -d clinic.example.com" in domain
    vhost = (vps.nginx / "sites-available" / "clinic_hours.conf").read_text()
    assert (
        "    listen 443 ssl;\n    listen [::]:443 ssl;\n    server_name clinic.example.com;"
        in vhost
    )
    assert "live/clinic.example.com/fullchain.pem;" in vhost
    address_server = vhost.split("    listen 8441 ssl;", 1)[1]
    assert "return 301 https://clinic.example.com$request_uri;" in address_server
    assert "include" not in address_server, "the address no longer serves the site itself"
    assert "systemctl reload nginx" in vps.calls()


def test_a_second_site_gets_its_own_port_and_redis_database(vps: Server) -> None:
    assert vps.run().returncode == 0
    vps.clear()
    second = vps.run(**_second(vps))
    assert second.returncode == 0, second.stderr + second.stdout
    assert second.stdout.rstrip().endswith(f"https://{IP}:8442/")
    assert _certbot(vps) == [], "the address's certificate is there already"
    assert "port 80: the server Let's Encrypt asks" not in second.stdout, "installed once"
    garden = vps.root.parent / "srv-garden"
    env = (garden / "shared" / ".env").read_text()
    assert "\nREDIS_URL=redis://127.0.0.1:6379/1\n" in env
    assert _sites(vps) == [
        f"clinic_hours {vps.root} {IP} 8441 0",
        f"garden_club {garden} {IP} 8442 1",
    ]
    for app, port in (("clinic_hours", 8441), ("garden_club", 8442)):
        vhost = (vps.nginx / "sites-available" / f"{app}.conf").read_text()
        assert f"    listen {port} ssl;\n" in vhost
        assert f"include {vps.nginx}/snippets/{app}-locations.conf;" in vhost
    assert (vps.systemd / "garden_club-web.service").is_file()
    assert sorted(path.name for path in (vps.nginx / "sites-enabled").iterdir()) == [
        "clinic_hours.conf",
        "garden_club.conf",
        "karni-acme.conf",
    ]


def test_another_site_s_port_stops_the_deploy(vps: Server) -> None:
    assert vps.run().returncode == 0
    refused = vps.run(**_second(vps, DEPLOY_IP_PORT="8441"))
    assert refused.returncode == 1
    assert "C911 port 8441 on this server is another site's" in refused.stderr
    assert "DEPLOY_IP_PORT=8442" in refused.stderr
    assert not (vps.root.parent / "srv-garden" / "releases").exists()


def test_a_port_another_vhost_listens_on_is_taken_too(vps: Server) -> None:
    enabled = vps.nginx / "sites-enabled"
    enabled.mkdir(parents=True)
    (enabled / "older-site.conf").write_text("server {\n    listen 8441 ssl;\n}\n")
    result = vps.run()
    assert result.returncode == 0, result.stderr
    assert result.stdout.rstrip().endswith(f"https://{IP}:8442/")


def test_two_sites_on_one_redis_database_are_refused(vps: Server) -> None:
    assert vps.run().returncode == 0
    garden = vps.root.parent / "srv-garden" / "shared"
    garden.mkdir(parents=True)
    # A site moved here with its .env: the database it had is the first site's here.
    env = (vps.root / "shared" / ".env").read_text()
    (garden / ".env").write_text(env)
    refused = vps.run(**_second(vps))
    assert refused.returncode == 1
    assert (
        "C914 REDIS_URL" in refused.stderr and "which the site clinic_hours uses" in refused.stderr
    )
    assert "redis://127.0.0.1:6379/1" in refused.stderr


def test_port_80_taken_by_another_default_server_stops_the_deploy(vps: Server) -> None:
    result = vps.run(FAKE_NGINX_FAIL_ON="default_server")
    assert result.returncode == 1
    assert "C910 nginx -t refused the shared port-80 server" in result.stderr
    assert not (vps.nginx / "sites-enabled" / "karni-acme.conf").exists()
    assert not (vps.nginx / "sites-available" / "karni-acme.conf").exists()
    assert _certbot(vps) == []


def test_no_certificate_for_the_address_stops_the_deploy(vps: Server) -> None:
    result = vps.run(FAKE_CERTBOT_FAIL="ip-")
    assert result.returncode == 1
    assert "C913 Let's Encrypt gave no certificate for 203.0.113.10" in result.stderr
    assert "Challenge failed for ip-203-0-113-10" in result.stderr


def test_without_an_address_or_a_certificate_there_is_nothing_to_serve(vps: Server) -> None:
    result = vps.run(DEPLOY_IP="", FAKE_CERTBOT_FAIL="clinic")
    assert result.returncode == 1
    assert "C912 there is no certificate for clinic.example.com" in result.stderr
    assert not (vps.root / "current").exists()


def test_the_address_and_port_are_kept_for_the_next_run(vps: Server) -> None:
    assert vps.run().returncode == 0
    again = vps.run(DEPLOY_IP="")
    assert again.returncode == 0, again.stderr
    assert again.stdout.rstrip().endswith(f"https://{IP}:8441/")


def test_a_revision_given_names_the_release(vps: Server) -> None:
    result = vps.run(DEPLOY_REVISION="3f2a91c")
    assert result.returncode == 0, result.stderr
    assert vps.current().endswith("-3f2a91c")
    assert vps.run(DEPLOY_REVISION="not a rev").returncode == 1


def test_restore_puts_a_backup_back_with_the_units_stopped(server: Server) -> None:
    first_deploy(server)
    server.clear()
    result = server.run("--restore", "20261026T030000Z")
    assert result.returncode == 0, result.stderr
    calls = server.calls()
    stop = calls.index("systemctl stop clinic_hours-web.service")
    folder = server.root / "shared"
    restore = calls.index(
        "backup manage.py karni_backup restore 20261026T030000Z --clean "
        f"--media-root {folder}/media to {folder}/backups"
    )
    migrate = calls.index("manage migrate in current")
    start = calls.index("systemctl start clinic_hours-web.service")
    assert stop < restore < migrate < start
    assert "restored 20261026T030000Z" in result.stdout


def test_restore_needs_a_name(server: Server) -> None:
    first_deploy(server)
    result = server.run("--restore")
    assert result.returncode == 1 and "--restore needs a backup's name" in result.stderr

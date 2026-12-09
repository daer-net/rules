#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Unit and negative-control tests for the daer-net/rules three-stage pipeline.

Run with:
    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import guard  # noqa: E402
import normalize  # noqa: E402
import plan  # noqa: E402
import should_publish  # noqa: E402
from adapters import adblock, cidr, dnsmasq, json_ip, local, v2fly  # noqa: E402


def _make_v2fly_tarball(dest: Path, files: dict[str, str]) -> Path:
    with tarfile.open(dest, "w:gz") as tf:
        for name, content in files.items():
            raw = content.encode("utf-8")
            info = tarfile.TarInfo(name=f"domain-list-community-master/data/{name}")
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))
    return dest


class AdapterTests(unittest.TestCase):
    def test_v2fly_includes_cycles_and_filters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tb = _make_v2fly_tarball(
                Path(tmp) / "v2fly.tar.gz",
                {
                    "root": "\n".join(
                        [
                            "# comment",
                            "example.com @cn",
                            "full:exact.example.org @ads",
                            "domain:sub.example.net",
                            "regexp:^bad.*$",
                            "keyword:ignored",
                            "include:child",
                        ]
                    ),
                    "child": "child.example.com\ninclude:root\n",
                },
            )
            archive = v2fly.V2FlyArchive(tb)
            rules = archive.extract("root")
            self.assertEqual(
                rules,
                [
                    "example.com",
                    "=exact.example.org",
                    "sub.example.net",
                    "child.example.com",
                ],
            )
            with self.assertRaises(SystemExit):
                archive.extract("does-not-exist")

    def test_adblock_splits_block_and_allow_and_skips_browser_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "list.txt"
            src.write_text(
                "\n".join(
                    [
                        "! Title: Test",
                        "||ads.example.com^",
                        "||tracker.example.net^$important",
                        "||script.example.org/ad.js",
                        "||third.example.org^$third-party",
                        "example.com##.ad-banner",
                        "@@||good.example.com^",
                        "0.0.0.0 hosts.example.com",
                        "127.0.0.1 localhost",
                        "plain.example.com",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            self.assertEqual(
                adblock.extract(src, "block"),
                [
                    "ads.example.com",
                    "tracker.example.net",
                    "hosts.example.com",
                    "plain.example.com",
                ],
            )
            self.assertEqual(adblock.extract(src, "allow"), ["good.example.com"])

    def test_dnsmasq_adapter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "cn.conf"
            src.write_text(
                "\n".join(
                    [
                        "# header",
                        "server=/baidu.com/114.114.114.114",
                        "address=/qq.com/0.0.0.0",
                        "not-a-dnsmasq-line",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            self.assertEqual(dnsmasq.extract(src), ["baidu.com", "qq.com"])

    def test_cidr_adapter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "ips.txt"
            src.write_text(
                "1.2.3.0/24 # comment\n2001:db8::/32\n10.0.0.1\ninvalid-line\n",
                encoding="utf-8",
            )
            self.assertEqual(cidr.extract(src), ["1.2.3.0/24", "2001:db8::/32", "10.0.0.1"])

    def test_json_ip_schemas(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            g = d / "goog.json"
            g.write_text(
                json.dumps(
                    {
                        "prefixes": [
                            {"ipv4Prefix": "8.8.8.0/24"},
                            {"ipv6Prefix": "2001:4860::/32"},
                        ]
                    }
                )
            )
            self.assertEqual(json_ip.extract(g, "google"), ["8.8.8.0/24", "2001:4860::/32"])

            f = d / "fastly.json"
            f.write_text(
                json.dumps({"addresses": ["151.101.0.0/16"], "ipv6_addresses": ["2a04:4e40::/32"]})
            )
            self.assertEqual(json_ip.extract(f, "fastly"), ["151.101.0.0/16", "2a04:4e40::/32"])

            iv = d / "asn.json"
            iv.write_text(
                json.dumps({"prefixes": {"ipv4": ["23.246.0.0/18"], "ipv6": ["2607:fb10::/32"]}})
            )
            self.assertEqual(json_ip.extract(iv, "ipverse"), ["23.246.0.0/18", "2607:fb10::/32"])

    def test_local_adapter_enforces_kind(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.rules"
            p.write_text("---\nname: test\n---\nexample.com\n=exact.com\n.sub.com\n")
            self.assertEqual(
                local.extract(p, "domain"), ["example.com", "=exact.com", ".sub.com"]
            )
            with self.assertRaises(SystemExit):
                local.extract(p, "ip")


class PlanAndGuardTests(unittest.TestCase):
    def test_real_repo_plan_is_valid(self) -> None:
        loaded = plan.load_plan(ROOT)
        self.assertGreaterEqual(len(loaded.sources), 10)
        self.assertGreaterEqual(len(loaded.sets), 20)

    def test_plan_rejects_unused_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config" / "sets").mkdir(parents=True)
            (root / "rules").mkdir()
            (root / "rules" / "p.rules").write_text("10.0.0.0/8\n")
            (root / "rules" / "a.rules").write_text("ad.example.com\n")
            (root / "rules" / "s.rules").write_text("svc.example.com\n")
            (root / "config" / "sources.toml").write_text(
                '[sources.unused]\nadapter = "cidr"\nurl = "https://example.com/a"\nfile = "a.txt"\n'
            )
            (root / "config" / "sets" / "geo.toml").write_text(
                '[sets.geo-private-ip]\nkind = "ip"\nsources = [{ file = "rules/p.rules" }]\n'
            )
            (root / "config" / "sets" / "adblock.toml").write_text(
                '[sets.adblock]\nkind = "domain"\nsources = [{ file = "rules/a.rules" }]\n'
            )
            (root / "config" / "sets" / "service.toml").write_text(
                '[sets.svc-test-site]\nkind = "domain"\nsources = [{ file = "rules/s.rules" }]\n'
            )
            with self.assertRaises(SystemExit) as ctx:
                plan.load_plan(root)
            self.assertIn("unused source", str(ctx.exception))

    def test_normalize_rejects_cross_kind_and_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_dir = root / ".cache" / "raw"
            out_dir = root / "dist" / "rules"
            raw_dir.mkdir(parents=True)
            out_dir.mkdir(parents=True)
            (raw_dir / "ips.txt").write_text("10.0.0.0/8\n")
            (raw_dir / "empty.txt").write_text("# only comments\n")

            sources = {
                "ips": plan.SourceSpec("ips", "cidr", "https://x", "ips.txt"),
                "empty": plan.SourceSpec("empty", "cidr", "https://y", "empty.txt"),
            }
            # Domain set consuming IP adapter must fail.
            bad_kind = plan.SetSpec("geo-bad-site", "geo", "domain", [plan.InputSpec(source="ips")])
            with self.assertRaises(SystemExit):
                normalize.normalize_set(root, raw_dir, out_dir, sources, bad_kind, {})

            # Empty set must fail.
            empty_set = plan.SetSpec("geo-empty-ip", "geo", "ip", [plan.InputSpec(source="empty")])
            with self.assertRaises(SystemExit):
                normalize.normalize_set(root, raw_dir, out_dir, sources, empty_set, {})

    def test_volume_drop_guard_blocks_large_drop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            prev = d / "prev.json"
            curr_ok = d / "curr_ok.json"
            curr_bad = d / "curr_bad.json"

            prev.write_text(
                json.dumps({"artifacts": [{"name": "geo-cn-ip", "v4_intervals": 1000}]})
            )
            curr_ok.write_text(
                json.dumps({"artifacts": [{"name": "geo-cn-ip", "v4_intervals": 900}]})
            )
            curr_bad.write_text(
                json.dumps({"artifacts": [{"name": "geo-cn-ip", "v4_intervals": 400}]})
            )

            self.assertEqual(guard.run_volume_guard(ROOT, curr_ok, prev, None), 0)
            self.assertEqual(guard.run_volume_guard(ROOT, curr_bad, prev, None), 1)

    def test_should_publish_fingerprint(self) -> None:
        m1 = {"artifacts": [{"file": "a.drb", "content_sha256": "abc"}]}
        m2 = {"artifacts": [{"file": "a.drb", "content_sha256": "def"}]}
        self.assertEqual(should_publish.fingerprint(m1), {"a.drb": "abc"})
        self.assertNotEqual(should_publish.fingerprint(m1), should_publish.fingerprint(m2))


if __name__ == "__main__":
    unittest.main()

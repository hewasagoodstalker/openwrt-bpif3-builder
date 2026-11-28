#!/usr/bin/env python3
"""Check OpenWrt upstream/PR #23231/feeds & AdGuardHome releases for BPI-F3."""

from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys
import urllib.error
import urllib.request

OPENWRT_RELEVANT_PREFIXES = (
    "target/linux/generic/",
    "target/linux/spacemit/",
    "include/kernel-",
    "package/network/services/dnsmasq/",
    "package/network/services/odhcpd/",
    "package/network/services/ppp/",
    "package/network/config/firewall4/",
    "package/network/utils/nftables/",
    "package/network/services/dropbear/",
    "package/network/services/uhttpd/",
    "package/libs/mbedtls/",
    "package/libs/libubox/",
    "package/libs/uclient/",
    "package/system/apk/",
    "package/system/procd/",
    "package/base-files/",
    "package/utils/busybox/",
    "package/utils/f2fs-tools/",
)

PACKAGES_FEED_PREFIXES = (
    "net/chrony/",
    "libs/gnutls/",
    "libs/nettle/",
    "libs/gmp/",
    "utils/i2c-tools/",
    "system/ca-certificates/",
)


def gh_get(path_or_url: str, token: str = ""):
    url = (
        path_or_url
        if path_or_url.startswith("https://")
        else f"https://api.github.com{path_or_url}"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "openwrt-bpif3-ci",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_prev_state(repo: str, token: str):
    if not repo:
        return None, None
    try:
        releases = gh_get(f"/repos/{repo}/releases?per_page=15", token)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None, None
        raise
    for rel in releases:
        tag = rel.get("tag_name", "")
        if not tag.startswith("bpif3-"):
            continue
        body = rel.get("body") or ""
        m = re.search(r"<!--\s*state:\s*(\{.*?\})\s*-->", body, re.S)
        if m:
            try:
                return tag, json.loads(m.group(1))
            except json.JSONDecodeError:
                pass
        return tag, None
    return None, None


def inspect_compare(repo_slug: str, old_sha: str, new_sha: str, prefixes: tuple, token: str):
    if not old_sha or old_sha == new_sha:
        return False, [], False
    try:
        cmp_data = gh_get(f"/repos/{repo_slug}/compare/{old_sha}...{new_sha}", token)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return True, ["(karşılaştırma bulunamadı / tarihçe güncellendi)"], True
        raise
    total_commits = cmp_data.get("total_commits", 0)
    files = cmp_data.get("files") or []
    matched_commits = []
    if total_commits > 250 or len(files) >= 300:
        return True, [f"(250+ commit farkı: {total_commits} commit)"], True

    hit_paths = [
        f.get("filename", "")
        for f in files
        if any(f.get("filename", "").startswith(p) for p in prefixes)
    ]
    if not hit_paths:
        return False, [], False

    for c in (cmp_data.get("commits") or [])[-15:]:
        msg = (c.get("commit", {}).get("message") or "").splitlines()[0]
        matched_commits.append(f"{c.get('sha', '')[:7]} {msg}")
    return True, matched_commits or hit_paths[:10], False


def write_outputs(outputs: dict):
    out_path = os.environ.get("GITHUB_OUTPUT", "").strip()
    lines = [f"{k}={v}" for k, v in outputs.items()]
    if out_path:
        with open(out_path, "a", encoding="utf-8") as fh:
            for line in lines:
                fh.write(line + "\n")
    else:
        for line in lines:
            print(line)


def main():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    event_name = os.environ.get("GITHUB_EVENT_NAME", "schedule").strip()
    force_build = os.environ.get("FORCE_BUILD", "false").strip().lower() == "true"
    summary_file = os.environ.get("SUMMARY_FILE", "/tmp/update_summary.txt").strip()

    main_info = gh_get("/repos/openwrt/openwrt/commits/main", token)
    openwrt_main_sha = main_info["sha"]

    pr_info = gh_get("/repos/openwrt/openwrt/pulls/23231", token)
    pr_merged = "true" if pr_info.get("merged") else "false"
    pr23231_sha = (pr_info.get("head") or {}).get("sha", "")

    pkg_feed_sha = gh_get("/repos/openwrt/packages/commits/master", token)["sha"]
    luci_feed_sha = gh_get("/repos/openwrt/luci/commits/master", token)["sha"]

    adguard_tag = ""
    adguard_url = ""
    adguard_pub = ""
    try:
        agh = gh_get("/repos/AdGuardTeam/AdGuardHome/releases/latest", token)
        adguard_tag = agh.get("tag_name", "")
        adguard_url = agh.get("html_url", "")
        adguard_pub = agh.get("published_at", "")
    except Exception:
        pass

    prev_tag, prev_state = get_prev_state(repo, token)

    reasons = []
    summary_lines = []
    should_build = False

    if event_name == "workflow_dispatch" or force_build:
        should_build = True
        reasons.append("Elle derleme tetiklendi")

    if not prev_state:
        should_build = True
        reasons.append("Önceki bpif3-* sürümü bulunamadı (ilk derleme)")
    else:
        old_main = prev_state.get("openwrt_main_sha", "")
        old_pr_sha = prev_state.get("pr23231_sha", "")
        old_pr_merged = str(prev_state.get("pr_merged", "false")).lower()
        old_pkg_sha = prev_state.get("packages_feed_sha", "")

        if old_pr_merged != "true" and pr_merged == "true":
            should_build = True
            reasons.append("PR #23231 resmi OpenWrt main dalına kabul edildi!")
        elif old_pr_sha and pr23231_sha and old_pr_sha != pr23231_sha:
            should_build = True
            reasons.append(f"PR #23231 güncellendi ({old_pr_sha[:7]} → {pr23231_sha[:7]})")

        hit_owrt, owrt_msgs, _ = inspect_compare(
            "openwrt/openwrt", old_main, openwrt_main_sha, OPENWRT_RELEVANT_PREFIXES, token
        )
        if hit_owrt:
            should_build = True
            reasons.append("OpenWrt çekirdek/sistem paketlerinde değişiklik var")
            summary_lines.append("OpenWrt main değişiklikleri:")
            summary_lines.extend(f"  - {m}" for m in owrt_msgs[:10])

        hit_pkg, pkg_msgs, _ = inspect_compare(
            "openwrt/packages", old_pkg_sha, pkg_feed_sha, PACKAGES_FEED_PREFIXES, token
        )
        if hit_pkg:
            should_build = True
            reasons.append("chrony/gnutls/i2c-tools feed paketlerinde değişiklik var")
            summary_lines.append("Feed paket değişiklikleri:")
            summary_lines.extend(f"  - {m}" for m in pkg_msgs[:10])

    adguard_notify = "false"
    if adguard_tag:
        prev_agh = (prev_state or {}).get("adguard_tag", "")
        recent = False
        if adguard_pub:
            try:
                pub_dt = datetime.fromisoformat(adguard_pub.replace("Z", "+00:00"))
                recent = (datetime.now(timezone.utc) - pub_dt) <= timedelta(hours=26)
            except ValueError:
                recent = False
        if prev_state is None or (adguard_tag != prev_agh and recent):
            adguard_notify = "true"

    if not reasons:
        reasons.append("BPI-F3 için ilgili güvenlik/sistem güncellemesi yok")

    reason_text = "; ".join(reasons)
    full_summary = [f"Sebep: {reason_text}"]
    if prev_tag:
        full_summary.append(f"Önceki sürüm: {prev_tag}")
    full_summary.append(f"OpenWrt main: {openwrt_main_sha[:10]}")
    full_summary.append(f"PR #23231: merged={pr_merged} ({pr23231_sha[:10]})")
    full_summary.append(f"packages feed: {pkg_feed_sha[:10]}")
    if adguard_tag:
        full_summary.append(f"AdGuard Home son sürüm: {adguard_tag}")
    if summary_lines:
        full_summary.append("")
        full_summary.extend(summary_lines)

    summary_body = "\n".join(full_summary)
    with open(summary_file, "w", encoding="utf-8") as sf:
        sf.write(summary_body + "\n")

    write_outputs(
        {
            "should_build": "true" if should_build else "false",
            "pr_merged": pr_merged,
            "openwrt_main_sha": openwrt_main_sha,
            "pr23231_sha": pr23231_sha,
            "packages_feed_sha": pkg_feed_sha,
            "luci_feed_sha": luci_feed_sha,
            "adguard_tag": adguard_tag,
            "adguard_url": adguard_url,
            "adguard_notify": adguard_notify,
            "reason": reason_text,
        }
    )

    if not os.environ.get("GITHUB_OUTPUT"):
        print("\n--- SUMMARY ---")
        print(summary_body)


if __name__ == "__main__":
    main()

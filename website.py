"""Read a few public HTML pages from a user-selected company website."""
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlsplit

import urllib3
from bs4 import BeautifulSoup
from requests.certs import where

from services import ServiceError


def site_host(value):
    value = value.strip().lower()
    if not value:
        raise ServiceError("Enter the company's public domain, for example rox.com.")
    try:
        url = urlsplit(value if "://" in value else "https://" + value)
    except ValueError:
        raise ServiceError("Invalid website domain.") from None
    if (url.scheme != "https" or url.path not in ("", "/") or url.query or url.fragment
            or not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}", url.netloc)):
        raise ServiceError("Use a public HTTPS domain without a path, port or credentials.")
    return url.netloc


def same_site(url, host):
    try:
        parts = urlsplit(url)
        return (parts.scheme == "https" and parts.netloc.lower() in {host, "www." + host}
                and not parts.query and not parts.fragment and "\\" not in url)
    except ValueError:
        return False


def get_html(host, path):
    # Connect to the validated IP, keeping hostname verification and TLS SNI.
    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(item[4][0]) for item in addresses]
        if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
            raise ServiceError("Only public websites are supported.")
        ip = min(ips, key=lambda addr: addr.version)
        with urllib3.HTTPSConnectionPool(str(ip), server_hostname=host, assert_hostname=host,
                                        cert_reqs="CERT_REQUIRED", ca_certs=where()) as pool:
            response = pool.urlopen("GET", path, headers={"Host": host, "User-Agent": "mini-Rox/1.0",
                                    "Accept": "text/html", "Accept-Encoding": "identity"},
                                    redirect=False, retries=False, preload_content=False,
                                    timeout=urllib3.Timeout(connect=4, read=8))
            try:
                if response.status in (301, 302, 303, 307, 308):
                    return None, response.headers.get("Location")
                if response.status != 200 or "text/html" not in response.headers.get("Content-Type", "").lower():
                    raise ServiceError(f"No public HTML at {host} (HTTP {response.status}).")
                content = response.read(2_000_001)
                if len(content) > 2_000_000:
                    raise ServiceError("The website exceeds the 2 MB page limit.")
                return content, None
            finally:
                response.close()
    except (OSError, urllib3.exceptions.HTTPError) as exc:
        raise ServiceError(f"Could not read {host} ({type(exc).__name__}). Check the domain or select Notes only.") from None


def fetch(url, host):
    for _ in range(4):
        if not same_site(url, host):
            raise ServiceError("The site redirected outside the selected domain. Check its official address.")
        parts = urlsplit(url)
        content, location = get_html(parts.hostname, parts.path or "/")
        if content is not None:
            return url, BeautifulSoup(content, "html.parser")
        if not location:
            break
        url = urljoin(url, location)
    raise ServiceError("Could not follow the website redirect.")


def extract(url, page):
    title = page.title.get_text(" ", strip=True) if page.title else urlsplit(url).netloc
    description = page.find("meta", attrs={"name": "description"})
    for tag in page.select("script, style, noscript, svg, nav, footer, header, form, iframe, [hidden]"):
        tag.decompose()
    lines = [description.get("content", "")] if description else []
    lines.extend((page.main or page.body or page).stripped_strings)
    text = " ".join(dict.fromkeys(" ".join(line.split()) for line in lines if line))
    if len(text) < 100:
        return None
    return {"title": title[:160], "url": url, "text": text[:4000]}


def research_site(domain):
    name = site_host(domain)
    host = name.removeprefix("www.")
    home, page = fetch(f"https://{name}/", host)
    links = {}
    for anchor in page.select("a[href]"):
        url = urljoin(home, anchor["href"]).split("#")[0]
        if not same_site(url, host) or url == home:
            continue
        path = urlsplit(url).path.lower().strip("/")
        if re.fullmatch(r"[a-z0-9/_-]+", path):
            for rank, pattern in enumerate((r"^(about(-us)?|company|company/about)$",
                                            r"funding|raises?-|series-[abc]", r"^(news|press|careers|team)$")):
                if re.search(pattern, path):
                    links[url] = rank
                    break
    sources = [extract(home, page)]
    for url in sorted(links, key=links.get)[:2]:
        try:
            final, subpage = fetch(url, host)
            sources.append(extract(final, subpage))
        except ServiceError:
            continue
    unique = {s["url"]: s for s in sources if s}
    if not unique:
        raise ServiceError("No readable company text found. The website may require JavaScript. Try Notes only.")
    return {"sources": list(unique.values()), "source_type": "website"}

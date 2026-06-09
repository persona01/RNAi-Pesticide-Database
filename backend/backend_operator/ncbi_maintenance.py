import json
import os
import re
import sys
import threading
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote


CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
CUSTOM_DEPS = os.path.join(BASE_DIR, ".deps")
if os.path.isdir(CUSTOM_DEPS) and CUSTOM_DEPS not in sys.path:
    sys.path.insert(0, CUSTOM_DEPS)

import requests

REQUEST_TIMEOUT = 20
DEFAULT_MAX_WORKERS = 4
DEFAULT_MAX_RPS = 3.0
USER_AGENT = "RNAiDatabaseMaintenance/1.0"
TOOL_NAME = "RNAiDatabaseMaintenance"
DEFAULT_EMAIL = "codex@example.com"


def configure_text_output():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def normalize_whitespace(text):
    if text is None:
        return ""
    text = re.sub(r"<[^>]+>", "", str(text))
    text = text.replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def normalize_taxon_name(name):
    """Normalize a scientific name for NCBI lookups and cache keys."""
    clean_name = normalize_whitespace(name)
    if not clean_name:
        return ""
    parts = clean_name.split(" ")
    if len(parts) >= 4 and parts[3][:1].isupper():
        parts = parts[:3]
    elif len(parts) == 3 and parts[2][:1].isupper():
        parts = parts[:2]
    return " ".join(parts)


def normalize_order_name(name):
    """Normalize a pest name used for order resolution."""
    return normalize_taxon_name(name)


def dedupe_preserve_order(items):
    seen = set()
    result = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


class RateLimiter:
    """A process-wide rate limiter shared by worker threads."""

    def __init__(self, max_per_second):
        self.min_interval = 1.0 / max_per_second if max_per_second and max_per_second > 0 else 0
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def wait(self):
        if self.min_interval <= 0:
            return
        sleep_for = 0.0
        with self._lock:
            now = time.monotonic()
            if now >= self._next_allowed:
                self._next_allowed = now + self.min_interval
                return
            sleep_for = self._next_allowed - now
            self._next_allowed += self.min_interval
        if sleep_for > 0:
            time.sleep(sleep_for)


class PersistentJsonCache:
    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        self._data = self._load()

    def _load(self):
        if not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def get(self, namespace, key, default=None):
        with self._lock:
            return self._data.get(namespace, {}).get(key, default)

    def set(self, namespace, key, value):
        with self._lock:
            bucket = self._data.setdefault(namespace, {})
            bucket[key] = value

    def save(self):
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2, sort_keys=True)


class NcbiEutilsClient:
    def __init__(self, cache=None, limiter=None, timeout=REQUEST_TIMEOUT, email=DEFAULT_EMAIL):
        self.cache = cache
        self.limiter = limiter or RateLimiter(DEFAULT_MAX_RPS)
        self.timeout = timeout
        self.email = email
        self.session = requests.Session()
        self.headers = {
            "User-Agent": USER_AGENT,
        }
        self.params = {
            "tool": TOOL_NAME,
            "email": email,
        }
        api_key = os.environ.get("NCBI_API_KEY")
        if api_key:
            self.params["api_key"] = api_key

    def _request_json(self, url, params, attempts=3):
        for attempt in range(attempts):
            try:
                self.limiter.wait()
                response = self.session.get(
                    url,
                    params=params,
                    headers=self.headers,
                    timeout=self.timeout,
                )
                if response.status_code == 200:
                    return response.json()
                if response.status_code in (429, 500, 502, 503, 504):
                    time.sleep(1.5 * (attempt + 1))
            except Exception:
                if attempt == attempts - 1:
                    return None
                time.sleep(1.5 * (attempt + 1))
        return None

    def _request_xml(self, url, params, attempts=3):
        for attempt in range(attempts):
            try:
                self.limiter.wait()
                response = self.session.get(
                    url,
                    params=params,
                    headers=self.headers,
                    timeout=self.timeout,
                )
                if response.status_code == 200:
                    return ET.fromstring(response.content)
                if response.status_code in (429, 500, 502, 503, 504):
                    time.sleep(1.5 * (attempt + 1))
            except Exception:
                if attempt == attempts - 1:
                    return None
                time.sleep(1.5 * (attempt + 1))
        return None

    def fetch_taxid(self, name):
        clean_name = normalize_taxon_name(name)
        if not clean_name:
            return None

        cache_key = normalize_order_name(clean_name)
        if self.cache:
            cached = self.cache.get("taxid_by_name", cache_key)
            if cached:
                return cached

        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
        params = {"db": "taxonomy", "term": clean_name, "retmode": "json", **self.params}
        data = self._request_json(url, params)
        if not data:
            return None

        id_list = data.get("esearchresult", {}).get("idlist", [])
        if not id_list:
            return None

        taxid = id_list[0]
        if self.cache:
            self.cache.set("taxid_by_name", cache_key, taxid)
        return taxid

    def fetch_order_from_taxid(self, taxid):
        if not taxid:
            return None

        cache_key = str(taxid).strip()
        if self.cache:
            cached = self.cache.get("order_by_taxid", cache_key)
            if cached:
                return cached

        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
        params = {"db": "taxonomy", "id": taxid, "retmode": "xml", **self.params}
        root = self._request_xml(url, params)
        if root is None:
            return None

        for taxon in root.findall(".//Taxon"):
            rank_node = taxon.find("Rank")
            if rank_node is not None and rank_node.text == "order":
                sci = taxon.find("ScientificName")
                if sci is not None and sci.text:
                    order = sci.text
                    if self.cache:
                        self.cache.set("order_by_taxid", cache_key, order)
                    return order

        main_taxon_rank = root.find(".//TaxaSet/Taxon/Rank")
        if main_taxon_rank is not None and main_taxon_rank.text == "order":
            sci = root.find(".//TaxaSet/Taxon/ScientificName")
            if sci is not None and sci.text:
                order = sci.text
                if self.cache:
                    self.cache.set("order_by_taxid", cache_key, order)
                return order
        return None

    def resolve_order(self, pest_name):
        clean_name = normalize_order_name(pest_name)
        if not clean_name:
            return None

        if self.cache:
            cached = self.cache.get("order_by_name", clean_name)
            if cached:
                return cached

        taxid = self.fetch_taxid(clean_name)
        if not taxid:
            return None

        order = self.fetch_order_from_taxid(taxid)
        if order and self.cache:
            self.cache.set("order_by_name", clean_name, order)
        return order

    def close(self):
        try:
            self.session.close()
        except Exception:
            pass

    def fetch_aliases(self, taxid: str) -> dict | None:
        """Fetch English synonyms and common names for a species via NCBI efetch.

        Parses <OtherNames> nodes from the taxonomy XML for <Synonym> and
        <CommonName> elements.  Results are cached under the
        ``aliases_by_taxid`` namespace.

        Returns ``{"synonyms": [...], "common_names": [...]}`` or *None* on
        failure.
        """
        if not taxid:
            return None
        cache_key = str(taxid).strip()
        if self.cache:
            cached = self.cache.get("aliases_by_taxid", cache_key)
            if cached:
                return cached

        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
        params = {"db": "taxonomy", "id": taxid, "retmode": "xml", **self.params}
        root = self._request_xml(url, params)
        if root is None:
            return None

        synonyms: list[str] = []
        common_names: list[str] = []
        for other_names in root.findall(".//OtherNames"):
            for name_elem in other_names:
                if name_elem.tag == "Synonym" and name_elem.text:
                    synonyms.append(name_elem.text.strip())
                elif name_elem.tag == "CommonName" and name_elem.text:
                    common_names.append(name_elem.text.strip())

        result = {
            "synonyms": dedupe_preserve_order(synonyms),
            "common_names": dedupe_preserve_order(common_names),
        }
        if self.cache:
            self.cache.set("aliases_by_taxid", cache_key, result)
        return result


def extract_unique_taxon_names(rows, column_name):
    unique = []
    seen = set()
    for row in rows:
        value = row[column_name]
        clean = normalize_taxon_name(value)
        if clean and clean not in seen:
            seen.add(clean)
            unique.append(clean)
    return unique


def fetch_chinese_names_gbif(
    scientific_name: str,
    session: requests.Session | None = None,
    timeout: int = 15,
) -> list[str]:
    """Fetch Chinese vernacular names for *scientific_name* via the GBIF API.

    Flow:
      1. ``GET /v1/species/match?name={name}`` -> ``usageKey``
      2. ``GET /v1/species/{usageKey}/vernacularNames?language=zho``

    GBIF is free, requires no API key, and has no strict rate limit.
    Returns a deduplicated list of Chinese names, or ``[]`` on failure.
    """
    close_session = session is None
    if session is None:
        session = requests.Session()
    try:
        # Step 1: resolve scientific name -> GBIF usage key
        resp = session.get(
            "https://api.gbif.org/v1/species/match",
            params={"name": scientific_name},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        usage_key = data.get("usageKey")
        if not usage_key:
            return []

        # Step 2: fetch Chinese vernacular names
        resp = session.get(
            f"https://api.gbif.org/v1/species/{usage_key}/vernacularNames",
            params={"language": "zho"},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        zh_names: list[str] = []
        for record in data.get("results", []):
            name = str(record.get("vernacularName") or "").strip()
            if name:
                zh_names.append(name)
        return dedupe_preserve_order(zh_names)
    except Exception:
        return []
    finally:
        if close_session:
            session.close()


def resolve_names_concurrently(names, resolver, limiter, max_workers=DEFAULT_MAX_WORKERS, desc="Resolving"):
    results = {}
    if not names:
        return results
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(resolver, name): name
            for name in names
        }
        for future in as_completed(future_map):
            name = future_map[future]
            try:
                results[name] = future.result()
            except Exception:
                results[name] = None
    return results


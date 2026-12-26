import gzip
import json
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict

MAP_FILE = "id_map_2.json"
OUT_FILE = "custom_guide_2.xml.gz"

def fetch_source(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = resp.read()
    if url.lower().endswith(".gz") or raw[:2] == b"\x1f\x8b":
        return gzip.decompress(raw)
    return raw

def parse_needed(xml_bytes, needed_ids):
    channels = {}
    programmes = defaultdict(list)
    root = ET.fromstring(xml_bytes)
    for elem in root:
        if elem.tag == "channel":
            cid = (elem.attrib.get("id") or "").strip()
            if cid in needed_ids:
                channels[cid] = elem
        elif elem.tag == "programme":
            cid = (elem.attrib.get("channel") or "").strip()
            if cid in needed_ids:
                programmes[cid].append(elem)
    return channels, programmes

def main():
    with open(MAP_FILE, encoding="utf-8") as fh:
        cfg = json.load(fh)

    sources = cfg["sources"]
    channel_map = cfg["channels"]

    needed_by_source = defaultdict(set)
    for chain in channel_map.values():
        items = chain if isinstance(chain, list) else [chain]
        for item in items:
            needed_by_source[item["source"]].add(item["source_id"])

    loaded = {}
    for src_name, url in sources.items():
        if not needed_by_source[src_name]:
            continue
        try:
            print(f"Fetching {src_name} ...")
            data = fetch_source(url)
            loaded[src_name] = parse_needed(data, needed_by_source[src_name])
        except Exception as exc:
            print(f"Skipping {src_name}: {exc}")
            loaded[src_name] = ({}, {})

    out_root = ET.Element("tv", {"generator-info-name": "custom-epg-merger"})
    written = 0
    for provider_id, chain in channel_map.items():
        items = chain if isinstance(chain, list) else [chain]
        chosen = None
        for item in items:
            src_ch, src_prog = loaded.get(item["source"], ({}, {}))
            sid = item["source_id"]
            if sid in src_ch and src_prog.get(sid):
                chosen = (src_ch[sid], src_prog[sid])
                break
        if not chosen:
            for item in items:
                src_ch, src_prog = loaded.get(item["source"], ({}, {}))
                sid = item["source_id"]
                if sid in src_ch:
                    chosen = (src_ch[sid], src_prog.get(sid, []))
                    break
        if not chosen:
            continue

        ch_elem, prog_list = chosen
        ch_copy = ET.fromstring(ET.tostring(ch_elem, encoding="utf-8"))
        ch_copy.attrib["id"] = provider_id
        out_root.append(ch_copy)

        for p_elem in prog_list:
            p_copy = ET.fromstring(ET.tostring(p_elem, encoding="utf-8"))
            p_copy.attrib["channel"] = provider_id
            out_root.append(p_copy)
        written += 1

    xml_out = ET.tostring(out_root, encoding="utf-8", xml_declaration=True)
    with gzip.open(OUT_FILE, "wb", compresslevel=6) as fh:
        fh.write(xml_out)
    print(f"Built {OUT_FILE} with {written} channels ({len(xml_out) // 1024} KB uncompressed).")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build guia.xml.gz with only the channels listed in channels.txt.

If a source can't be downloaded or read, or has no programmes for a channel, what the previous guide had is kept.
"""
import gzip
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

SOURCE_URL = os.environ.get("SOURCE_URL", "https://epgshare01.online/epgshare01/epg_ripper_{}.xml.gz")
SOURCE_URLS = {
    "dobleM": "https://raw.githubusercontent.com/davidmuma/EPG_dobleM/master/guiafanart_sincolor1.xml.gz",
}
CHANNELS = "channels.txt"
GUIDE = "guia.xml.gz"
KEEP_PAST = timedelta(hours=6)


def strip(element):
    """Remove the spaces and line breaks between tags."""
    for child in element.iter():
        child.tail = None
        if child.text and not child.text.strip():
            child.text = None
    return element


def read_guide(stream, wanted):
    """Return {channel id: (channel element, [programme elements])} of the wanted channels."""
    channels, programmes, oldest = {}, {}, datetime.now(timezone.utc) - KEEP_PAST
    events = ET.iterparse(stream, events=("start", "end"))
    root = next(events)[1]
    depth = 0
    for event, element in events:
        depth += 1 if event == "start" else -1
        if event != "end" or depth != 0:
            continue
        if element.tag == "channel" and element.get("id") in wanted:
            channels[element.get("id")] = strip(element)
        elif element.tag == "programme" and element.get("channel") in wanted:
            if datetime.strptime(element.get("stop"), "%Y%m%d%H%M%S %z") > oldest:
                programmes.setdefault(element.get("channel"), []).append(strip(element))
        root.clear()
    return {name: (channels[name], programmes[name]) for name in channels if name in programmes}


def main():
    sources = {}
    with open(CHANNELS, encoding="utf-8") as lines:
        for line in lines:
            if line.strip() and not line.startswith("#"):
                source, channel = line.split(maxsplit=1)
                sources.setdefault(source, []).append(channel.strip())
    wanted = {channel for channels in sources.values() for channel in channels}

    guide = {}
    if os.path.exists(GUIDE):
        with gzip.open(GUIDE) as stream:
            guide = read_guide(stream, wanted)

    updated = 0
    for source, channels in sources.items():
        try:
            request = urllib.request.Request(SOURCE_URLS.get(source, SOURCE_URL.format(source)), headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=120) as response, gzip.open(response) as stream:
                found = read_guide(stream, set(channels))
        except Exception as error:
            print(f"::warning::{source}: {error!r}; keeping the previous programmes")
            continue
        missing = [channel for channel in channels if channel not in found]
        if missing:
            print(f"{source}: no new programmes for {', '.join(missing)}")
        guide.update(found)
        updated += len(found)
        print(f"{source}: {len(found)} of {len(channels)} channels")
    if not updated:
        sys.exit("No source could be read; the guide is left as it was")

    root = ET.Element("tv")
    root.extend(channel for channel, _ in guide.values())
    for _, programmes in guide.values():
        root.extend(programmes)
    # mtime=0: the same programmes always give the same file
    data = gzip.compress(ET.tostring(root, encoding="utf-8", xml_declaration=True), mtime=0)
    with open(GUIDE + ".new", "wb") as output:
        output.write(data)
    os.replace(GUIDE + ".new", GUIDE)
    print(f"{GUIDE}: {len(guide)} of {len(wanted)} channels, {len(data) // 1024} KB")


if __name__ == "__main__":
    main()

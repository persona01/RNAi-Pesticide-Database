# -*- coding: utf-8 -*-
import json, re

with open('D:/Profession/RNAi_Database/project/quasar-main/public/data/RNAi_Pesticide_Timeline.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Full schema template (Chinese aliases + col0-col4)
def make_entry(time, title, group, event, link):
    return {
        "Group": group, "col0": group,
        "鏃堕棿": time, "Time": time, "col1": time,
        "鏍囬": title, "Title": title, "col2": title,
        "浜嬩欢": event, "Event": event, "col3": event,
        "閾炬帴": link, "Link": link, "col4": link
    }

# New entries to inject (8 records)
new_entries = [
    make_entry("1990", "Discovery of RNAi in petunia petals", "",
        'Napoli et al.\r\nIntroduced chalcone synthase gene into petunia; both transgene and endogenous gene were simultaneously silenced \u2014 first observation of "co-suppression".',
        "https://doi.org/10.1105/tpc.2.4.279"),
    make_entry("", "", "",
        "van der Krol et al.\r\nIndependently confirmed that adding homologous gene copies to petunia suppresses expression of both endogenous and transgene copies.",
        "https://doi.org/10.1105/tpc.2.4.291"),
    make_entry("1992", "Discovery of RNAi in Fungus", "",
        'Romano & Macino\r\nIntroduced homologous sequences into Neurospora crassa, causing transient gene inactivation \u2014 termed "quelling". Extended gene silencing from plants to fungi.',
        "https://doi.org/10.1111/j.1365-2958.1992.tb02202.x"),
    make_entry("1995", "Discovery of RNAi in Caenorhabditis elegans", "",
        "Guo & Kemphues\r\nSense RNA injection into C. elegans silenced the par-1 gene, matching antisense RNA effect \u2014 hinting that dsRNA intermediates, not antisense RNA, drive gene silencing.",
        "https://doi.org/10.1016/0092-8674(95)90082-9"),
    make_entry("1998", "The mechanism of RNAi", "",
        "Fire et al.\r\ndsRNA injected into C. elegans triggered potent and specific gene silencing \u2014 named RNA interference (RNAi). Awarded the 2006 Nobel Prize.",
        "https://doi.org/10.1038/35888"),
    make_entry("2006", "Nobel Prize for RNAi", "",
        "Fire & Mello awarded the Nobel Prize in Physiology or Medicine for the discovery of RNAi.",
        "https://www.nobelpress.org/prizes/overall/2006"),
    make_entry("2007", "Important experimental progress", "MON87411 product",
        "Baum et al.\r\nFeeding synthetic dsRNA targeting midgut genes killed western corn rootworm (Diabrotica virgifera) larvae \u2014 direct proof-of-concept for MON87411.",
        "https://doi.org/10.1038/nbt1359"),
    make_entry("", "", "MON87411 product",
        "Mao et al.\r\nCotton plants expressing dsRNA against a bollworm P450 gene impaired larval detoxification of gossypol. Demonstrated plant-mediated RNAi for insect resistance.",
        "https://doi.org/10.1038/nbt1352"),
]

# Remove existing entries for the target years
target_years = {"1990", "1992", "1995", "1998", "2006", "2007"}
filtered = [e for e in data if e.get("Time", "").strip() not in target_years]

# Also remove continuation entries (empty Time) that immediately follow a removed year
# by checking if they belong to a removed event
cleaned = []
skip_next_empty = False
for e in data:
    t = e.get("Time", "").strip()
    if t in target_years:
        skip_next_empty = True
        continue
    if t == "" and skip_next_empty:
        # Check if this is a continuation of a removed event
        # Continuation entries have empty Time AND empty Title
        if e.get("Title", "").strip() == "":
            continue
        else:
            skip_next_empty = False
    else:
        skip_next_empty = False
    cleaned.append(e)

# Inject new entries
final = cleaned + new_entries

# Sort: group events (non-empty Time starts an event, empty Time is continuation)
# Assign each entry an effective sort key = its own Time or its parent's Time
def parse_year(s):
    """Extract first 4-digit year from Time string for sorting."""
    m = re.search(r'(\d{4})', s)
    return int(m.group(1)) if m else 9999

# Build events: list of (sort_key, [entries])
events = []
current_key = 9999
current_group = []
for e in final:
    t = e.get("Time", "").strip()
    if t != "":
        # New event starts
        if current_group:
            events.append((current_key, current_group))
        current_key = parse_year(t)
        current_group = [e]
    else:
        # Continuation of current event
        current_group.append(e)
if current_group:
    events.append((current_key, current_group))

# Sort events by year
events.sort(key=lambda x: x[0])

# Flatten
sorted_data = []
for _, entries in events:
    sorted_data.extend(entries)

# Write back
with open('D:/Profession/RNAi_Database/project/quasar-main/public/data/RNAi_Pesticide_Timeline.json', 'w', encoding='utf-8') as f:
    json.dump(sorted_data, f, ensure_ascii=False, indent=2)

print(f"Done: {len(data)} -> {len(sorted_data)} entries")

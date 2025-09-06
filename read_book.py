import os, re, json
from collections import defaultdict
from nbt import nbt

def save_books_by_name(dat_path: str, out_dir: str) -> list[str]:
    """
    Collects Book and Quill text data from the players inventory and saves it as Markdown notes
    """
    os.makedirs(out_dir, exist_ok=True)

    def as_str(x):
        try: return x.value
        except AttributeError: return x

    def flatten_text_component(s):
        s = as_str(s)
        if not isinstance(s, str):
            return ""
        if not s or s[0] not in "{[":
            return s
        try:
            obj = json.loads(s)
        except Exception:
            return s
        def f(x):
            if isinstance(x, str): return x
            if isinstance(x, list): return "".join(f(e) for e in x)
            if isinstance(x, dict):
                if "translate" in x:
                    withs = x.get("with", [])
                    return x["translate"] + (" " + " ".join(f(w) for w in withs) if withs else "")
                return x.get("text", "") + "".join(f(e) for e in x.get("extra", []))
            return ""
        return f(obj)

    def read_filterable(tag):
        # 1.20.5+ page may be TAG_Compound {raw, filtered} or a plain TAG_String
        if isinstance(tag, nbt.TAG_String):
            return flatten_text_component(tag.value)
        if isinstance(tag, nbt.TAG_Compound):
            if "filtered" in tag:
                return flatten_text_component(tag["filtered"].value)
            if "raw" in tag:
                return flatten_text_component(tag["raw"].value)
        return ""

    def pages_from_item(item):
        # New components (1.20.5+)
        if "components" in item:
            comps = item["components"]
            if "minecraft:writable_book_content" in comps and "pages" in comps["minecraft:writable_book_content"]:
                return [read_filterable(p) for p in comps["minecraft:writable_book_content"]["pages"]]
            if "minecraft:written_book_content" in comps and "pages" in comps["minecraft:written_book_content"]:
                return [read_filterable(p) for p in comps["minecraft:written_book_content"]["pages"]]
        # Old layout
        if "tag" in item:
            tag = item["tag"]
            if "filtered_pages" in tag:
                return [flatten_text_component(p) for p in tag["filtered_pages"]]
            if "pages" in tag:
                return [flatten_text_component(p) for p in tag["pages"]]
        return []

    def get_custom_name(item):
        # Prefer explicit custom name (what you set via anvil)
        if "components" in item and "minecraft:custom_name" in item["components"]:
            return flatten_text_component(item["components"]["minecraft:custom_name"].value)
        if "tag" in item and "display" in item["tag"] and "Name" in item["tag"]["display"]:
            return flatten_text_component(item["tag"]["display"]["Name"].value)
        
        # Fallbacks: written book title if present
        if "components" in item and "minecraft:written_book_content" in item["components"]:
            c = item["components"]["minecraft:written_book_content"]
            if "title" in c:
                return as_str(c["title"])
        if "tag" in item and "title" in item["tag"]:
            return as_str(item["tag"]["title"])
        return None

    def sanitize_filename(name: str) -> str:
        name = (name or "").strip()
        if not name:
            name = "book"
        # Replace whitespace with underscores, drop unsafe chars, trim length
        name = re.sub(r"\s+", "_", name)
        name = re.sub(r"[^A-Za-z0-9._\-]", "", name)
        name = name.strip("._-")
        return name[:80] or "book"

    def is_book(item_id: str) -> bool:
        return item_id in ("minecraft:writable_book", "minecraft:written_book")

    def iter_nested_items(item):
        # Shulker boxes carried by the player
        if "tag" in item and "BlockEntityTag" in item["tag"]:
            bet = item["tag"]["BlockEntityTag"]
            if "Items" in bet:
                for it in bet["Items"]:
                    yield it
        # Bundles (1.20.5+)
        if "components" in item and "minecraft:bundle_contents" in item["components"]:
            cont = item["components"]["minecraft:bundle_contents"]
            if "items" in cont:
                for sub in cont["items"]:
                    virt = nbt.TAG_Compound()
                    if "id" in sub: virt["id"] = sub["id"]
                    if "count" in sub: virt["Count"] = sub["count"]
                    if "components" in sub: virt["components"] = sub["components"]
                    if "tag" in sub: virt["tag"] = sub["tag"]
                    yield virt

    # Load containers
    n = nbt.NBTFile(dat_path, "rb")
    containers = []
    if "Inventory" in n:
        containers.append(n["Inventory"])
        if "EnderItems" in n:
            containers.append(n["EnderItems"])
    elif "Data" in n and "Player" in n["Data"] and "Inventory" in n["Data"]["Player"]:
        p = n["Data"]["Player"]
        containers.append(p["Inventory"])
        if "EnderItems" in p:
            containers.append(p["EnderItems"])

    # Collect (name, pages) pairs (and keep original order)
    books = []
    def walk(container):
        for it in container:
            iid = as_str(it.get("id", ""))
            if is_book(iid):
                name = get_custom_name(it) or "book"
                pages = pages_from_item(it)
                books.append((name, pages))
            for sub in iter_nested_items(it):
                walk([sub])

    for lst in containers:
        walk(lst)

    seen = defaultdict(int)
    written_paths = []
    for name, pages in books:
        base = sanitize_filename(name)
        seen[base] += 1
        suffix = "" if seen[base] == 1 else f"_{seen[base]}"
        fname = f"{base}{suffix}.md"
        path = os.path.join(out_dir, fname)

        with open(path, "w", encoding="utf-8") as f:
            if pages:
                for i, p in enumerate(pages, 1):
                    f.write(f"## Page {i}\n{p}\n\n")
            else:
                f.write("(no pages)\n")
        written_paths.append(path)

    return written_paths

dat_path = input("Enter DAT (level.dat or <UUID>.dat) file path: ")
out_dir = input("Enter path to store the Book and Quill notes: ")

paths = save_books_by_name(
    dat_path,
    out_dir
)
print("Saved:", *paths, sep="\n- ")
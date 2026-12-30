"""Durable menu overrides. Original dishes remain the baseline across releases."""
import json
import re
from hashlib import sha256
from io import BytesIO
from functools import lru_cache

from flask import Response, abort, flash, redirect, render_template, request, url_for
from PIL import Image, ImageOps

SCHEMA = """
CREATE TABLE IF NOT EXISTS menu_changes (
    dish_id INTEGER PRIMARY KEY, revision INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('available','sold','deleted')),
    details TEXT NOT NULL, previous_names TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS menu_photos (digest TEXT PRIMARY KEY, image BYTEA NOT NULL);
"""


def encode_photo(file):
    try:
        with Image.open(file.stream, formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > 20000000 or getattr(source, "is_animated", False):
                raise ValueError
            source.thumbnail((1200, 1200))
            photo = ImageOps.exif_transpose(source).convert("RGB")
            photo.info.clear()
            buf = BytesIO()
            photo.save(buf, "WEBP", quality=84)
            return buf.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, OverflowError):
        raise ValueError("Choose a still JPEG, PNG or WebP photo up to 20 megapixels.") from None


def photo_url(key):
    if key.startswith("upload-"):
        return url_for("menu_photo", digest=key[7:])
    return url_for("static", filename="dishes/" + key + ".webp")


# Only recognized declarations can pass an exclusion filter. Keep free-text
# notes visible to staff and guests without guessing what an unknown phrase means.
ALLERGEN_GROUPS = {
    "milk": ("Milk / dairy", "milk dairy ghee paneer yoghurt yogurt butter cream cheese lactose curd"),
    "wheat": ("Wheat / gluten", "wheat gluten barley rye maida atta"),
    "nuts": ("Tree nuts", "nut nuts cashew cashews pistachio pistachios almond almonds walnut walnuts hazelnut hazelnuts pecan pecans"),
    "peanut": ("Peanuts", "peanut peanuts groundnut groundnuts"),
    "egg": ("Egg", "egg eggs"),
    "soy": ("Soy", "soy soya soybean soybeans tofu"),
    "fish": ("Fish", "fish"),
    "shellfish": ("Shellfish", "shellfish crustacean crustaceans prawn prawns shrimp crab lobster molluscs"),
    "sesame": ("Sesame", "sesame til"),
    "mustard": ("Mustard", "mustard"),
    "coconut": ("Coconut", "coconut"),
    "lentils": ("Lentils", "lentil lentils dal"),
    "chickpeas": ("Chickpeas", "chickpea chickpeas chana besan"),
    "legumes": ("Legumes", "legume legumes pulses"),
    "rice": ("Rice", "rice"),
}
_ALIASES = {word: key for key, (_, words) in ALLERGEN_GROUPS.items() for word in words.split()}


def allergen_tags(declaration):
    text = declaration.strip().casefold()
    if text == "none":
        return ""
    tokens = re.findall(r"\w+", text.replace("tree nuts", "nuts").replace("tree nut", "nut"))
    tags = {_ALIASES.get(token, "unknown") for token in tokens if token not in {"and", "contains"}}
    if not tags or text.startswith(("ask ", "check ")):
        return "unknown"
    # A generic "nuts" entry does not distinguish peanuts from tree nuts.
    if {"nut", "nuts"}.intersection(tokens) and "tree nut" not in text:
        tags.add("peanut")
    if "legumes" in tags:
        tags.update(("soy", "peanut", "chickpeas", "lentils"))
    elif tags.intersection(("soy", "peanut", "chickpeas", "lentils")):
        tags.add("legumes")
    return " ".join(sorted(tags))


class Catalog:
    allergens = ALLERGEN_GROUPS
    tags = staticmethod(allergen_tags)

    def __init__(self, defaults, sections, rows, rewards):
        self.dishes = dict(defaults)
        self.state = dict.fromkeys(defaults, "available")
        self.revision = dict.fromkeys(defaults, 0)
        self.names = {}
        for key, version, state, details, names in rows:
            self.dishes[key] = tuple(json.loads(details))
            self.state[key] = state
            self.revision[key] = version
            self.names[key] = json.loads(names)
        self.photos = {}
        groups = {section: {} for section in sections}
        for key, dish in self.dishes.items():
            for name in self.names.get(key, []) + [dish[0]]:
                self.photos[name] = dish[7]
                if key in rewards:
                    self.photos[name + " (reward)"] = dish[7]
            if self.state[key] != "deleted":
                groups[dish[10] if len(dish) > 10 else dish[1]][key] = dish
        self.photos["Mango Lassi (meal deal)"] = self.dishes[5][7]
        self.deal = (self.available(5) and self.dishes[5][0] == defaults[5][0]
                     and self.dishes[1][0] == defaults[1][0] and self.dishes[5][9] == "Veg")
        # Soft deletion keeps the sum monotonic across edits and restores.
        self.version = str(sum(self.revision.values()))
        self.groups = {s: items for s, items in groups.items() if items}

    def available(self, key):
        return self.state.get(key) == "available"


def install(app, defaults, groups, stations, rewards, read, write):
    sections = {s: next(iter(dishes.values()))[1] for s, dishes in groups.items()}
    app.jinja_env.globals["photo_url"] = photo_url

    @lru_cache(maxsize=4)
    def snapshot(rows):
        return Catalog(defaults, sections, rows, rewards)

    def current():
        rows = read("SELECT dish_id,revision,state,details,previous_names FROM menu_changes ORDER BY dish_id")
        return snapshot(tuple((r["dish_id"], r["revision"], r["state"], r["details"], r["previous_names"]) for r in rows))

    @app.get("/menu-photo/<digest>.webp")
    def menu_photo(digest):
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            abort(404)
        rows = read("SELECT image FROM menu_photos WHERE digest=?", (digest,))
        if not rows:
            abort(404)
        return Response(bytes(rows[0]["image"]), mimetype="image/webp")

    @app.get("/ops/menu")
    def manage_menu():
        return render_template("ops.html", tab="menu", catalog=current(), sections=sections)

    def edited(dishes, key, photo):
        def field(name, limit, choices=None):
            value = request.form.get(name, "").strip()
            if not value or len(value) > limit or (choices and value not in choices):
                raise ValueError("Check the " + name + " field.")
            return value

        name = field("name", 70)
        section = field("section", 40, sections)
        price = field("price", 5)
        if not price.isascii() or not price.isdecimal() or int(price) < 1:
            raise ValueError("Use a whole rupee price from ₹1 to ₹99,999.")
        if any(name.casefold() in (n.casefold() for n in [item[0]] + dishes.names.get(k, []))
               for k, item in dishes.dishes.items() if k != key):
            raise ValueError("That dish name is already in use. Check deleted dishes too.")
        if name.lower().endswith((" (reward)", " (meal deal)")):
            raise ValueError("Choose a name without the reward or meal deal suffix.")
        if not photo and key not in dishes.dishes:
            raise ValueError("Choose a dish photo.")
        return (name, sections[section], field("description", 240), int(price), field("allergens", 140),
                field("spice", 10, ("Mild", "Medium", "Hot")), field("station", 15, stations),
                photo or dishes.dishes[key][7], "portions" in request.form,
                field("diet", 10, ("Veg", "Non-veg")), section)

    @app.post("/ops/menu")
    def save_menu():
        form = request.form
        action = form.get("action")
        if action not in ("save", "sold", "available", "delete", "restore"):
            abort(400)
        try:
            key = form.get("id", type=int)
            version = form.get("revision", type=int)
            upload = request.files.get("photo")
            image = encode_photo(upload) if upload and action == "save" else None
            digest = sha256(image).hexdigest() if image else None
            with write() as conn:
                menu = current()
                adding = key == 0 and action == "save" and version == 0
                if adding:
                    key = max(10000, max(menu.dishes) + 1)
                elif key not in menu.dishes or version != menu.revision[key] or (
                        (action == "restore") != (menu.state[key] == "deleted")):
                    raise ValueError("Menu changed on another device. Check the latest dish and try again.")
                names = list(menu.names.get(key, []))
                if action == "save":
                    dish = edited(menu, key, "upload-" + digest if image else None)
                    if not adding and menu.dishes[key][0] != dish[0]:
                        names = sorted(set(names + [menu.dishes[key][0]]))
                    state = "sold" if "sold" in form else "available"
                    if image:
                        conn.execute("INSERT INTO menu_photos VALUES(?,?) ON CONFLICT DO NOTHING", (digest, image))
                else:
                    dish = menu.dishes[key]
                    state = {"delete": "deleted", "restore": "sold"}.get(action, action)
                conn.execute("""INSERT INTO menu_changes(dish_id,revision,state,details,previous_names)
                    VALUES(?,?,?,?,?) ON CONFLICT(dish_id) DO UPDATE SET revision=excluded.revision,
                    state=excluded.state, details=excluded.details, previous_names=excluded.previous_names""",
                    (key, version + 1, state, json.dumps(dish), json.dumps(names)))
            flash(dish[0] + " · " + {"deleted": "Deleted from menu", "sold": "Sold out", "available": "Available"}[state])
        except ValueError as exc:
            flash(str(exc))
        return redirect(url_for("manage_menu"))

    return current

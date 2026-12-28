import os
import hmac
import math
import secrets
from hashlib import sha256
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
import socket
import subprocess
from functools import lru_cache
from ipaddress import IPv4Address
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from json import dumps, loads
from time import monotonic, time
from threading import BoundedSemaphore, Lock

from markupsafe import Markup
from tempfile import TemporaryFile
from flask import Flask, Response, abort, flash, g, redirect, render_template, request, send_file, session, url_for
from table_codes import qr_svg, wifi_svg
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent
MENU = {
    1: ("Paneer Makhani", "Mains", "Cottage cheese in a rich tomato-butter gravy", 320, "Milk, cashews", "Medium", "Curry", "paneer", True, "Veg", "Bhaji"),
    2: ("Dal Makhani", "Mains", "Slow-cooked black lentils finished with cream", 280, "Milk", "Mild", "Curry", "dal", True, "Veg", "Dal"),
    3: ("Veg Biryani", "Mains", "Saffron basmati, seasonal vegetables and raita", 300, "Milk", "Medium", "Curry", "biryani", False, "Veg", "Rice & Biryani"),
    4: ("Garlic Naan", "Mains", "Tandoor bread brushed with garlic butter", 70, "Wheat, milk", "Mild", "Tandoor", "naan", False, "Veg", "Chapati & Paratha"),
    5: ("Mango Lassi", "Drinks", "Chilled mango and yogurt", 120, "Milk", "Mild", "Drinks", "lassi", False, "Veg", "Traditional"),
    6: ("Gulab Jamun", "Desserts & Ice Cream", "Two warm dumplings in cardamom syrup", 80, "Wheat, milk", "Mild", "Curry", "jamun", False, "Veg", "Sweets"),
    7: ("Paneer Tikka", "Starters", "Charred paneer with peppers and mint chutney", 260, "Milk", "Medium", "Tandoor", "tikka", False, "Veg"),
    8: ("Masala Chai", "Drinks", "Black tea simmered with milk and spices", 60, "Milk", "Mild", "Drinks", "chai", False, "Veg", "Tea & Coffee"),
    9: ("Aloo Samosa", "Starters", "Two crisp pastry pockets filled with spiced potatoes and peas", 120, "Wheat", "Medium", "Snacks", "samosa", False, "Veg"),
    10: ("Onion Pakora", "Starters", "Sliced onions fried in chickpea batter, served with green chutney", 140, "Chickpeas", "Medium", "Snacks", "pakora", False, "Veg"),
    11: ("Aloo Tikki", "Starters", "Golden potato patties with tamarind and coriander chutneys", 150, "Check with staff for chutney ingredients", "Medium", "Snacks", "aloo", False, "Veg"),
    12: ("Dahi Vada", "Starters", "Soft lentil dumplings in yogurt with roasted cumin and chutney", 160, "Milk, lentils", "Mild", "Snacks", "vada", False, "Veg"),
    13: ("Dhokla", "Starters", "Steamed savoury cakes finished with mustard seeds and curry leaves", 130, "Mustard", "Mild", "Snacks", "dhokla", False, "Veg"),
    14: ("Palak Paneer", "Mains", "Paneer cubes simmered in a spinach gravy with garlic and cumin", 310, "Milk", "Medium", "Curry", "palak-paneer", True, "Veg", "Bhaji"),
    15: ("Chana Masala", "Mains", "Chickpeas cooked with tomatoes, ginger and toasted spices", 230, "Chickpeas", "Medium", "Curry", "chana-masala", True, "Veg", "Bhaji"),
    16: ("Aloo Gobi", "Mains", "Potatoes and cauliflower tossed with turmeric, cumin and coriander", 220, "Ask staff about spice blends", "Medium", "Curry", "aloo-gobi", True, "Veg", "Bhaji"),
    17: ("Chapati", "Mains", "Soft whole-wheat flatbread cooked on a hot griddle", 35, "Wheat", "Mild", "Tandoor", "chapati", False, "Veg", "Chapati & Paratha"),
    18: ("Aloo Paratha", "Mains", "Whole-wheat flatbread filled with spiced mashed potatoes", 90, "Wheat, milk", "Medium", "Tandoor", "aloo-paratha", False, "Veg", "Chapati & Paratha"),
    19: ("Puri", "Mains", "Two puffed, golden whole-wheat breads served warm", 55, "Wheat", "Mild", "Tandoor", "puri", False, "Veg", "Chapati & Paratha"),
    20: ("Masala Chaas", "Drinks", "Chilled buttermilk seasoned with roasted cumin and coriander", 75, "Milk", "Mild", "Drinks", "chaas", False, "Veg", "Traditional"),
    21: ("Filter Coffee", "Drinks", "South Indian filter coffee poured with hot, frothy milk", 85, "Milk", "Mild", "Drinks", "filter-coffee", False, "Veg", "Tea & Coffee"),
    22: ("Thandai", "Drinks", "Chilled milk blended with almonds, fennel and cardamom", 130, "Milk, almonds", "Mild", "Drinks", "thandai", False, "Veg", "Traditional"),
    23: ("Rasmalai", "Desserts & Ice Cream", "Soft cheese patties in chilled cardamom milk with pistachios", 145, "Milk, pistachios", "Mild", "Curry", "rasmalai", False, "Veg", "Sweets"),
    24: ("Jalebi", "Desserts & Ice Cream", "Crisp golden spirals dipped in sugar syrup", 95, "Wheat", "Mild", "Curry", "jalebi", False, "Veg", "Sweets"),
    25: ("Gajar Halwa", "Desserts & Ice Cream", "Grated carrots slow-cooked with milk, ghee and nuts", 135, "Milk, almonds, cashews", "Mild", "Curry", "gajar-halwa", False, "Veg", "Sweets"),
    26: ("Chicken Tikka", "Starters", "Boneless chicken marinated in yogurt and grilled over charcoal", 290, "Milk", "Medium", "Tandoor", "chicken-tikka", False, "Non-veg"),
    27: ("Chicken 65", "Starters", "Crisp chicken bites tossed with red chilli, garlic and curry leaves", 280, "Egg, wheat", "Hot", "Snacks", "chicken-65", False, "Non-veg"),
    28: ("Tandoori Chicken", "Starters", "Bone-in chicken roasted with yogurt, paprika and warming spices", 330, "Milk", "Medium", "Tandoor", "tandoori-chicken", False, "Non-veg"),
    29: ("Butter Chicken", "Mains", "Grilled chicken in a creamy tomato gravy finished with butter", 370, "Milk, cashews", "Mild", "Curry", "butter-chicken", True, "Non-veg", "Non-veg Curries"),
    30: ("Mutton Rogan Josh", "Mains", "Slow-cooked mutton with Kashmiri chilli, fennel and ginger", 440, "Milk", "Medium", "Curry", "rogan-josh", True, "Non-veg", "Non-veg Curries"),
    31: ("Kerala Fish Moilee", "Mains", "Fish simmered in coconut milk with ginger and green chilli", 390, "Fish, coconut", "Mild", "Curry", "fish-moilee", True, "Non-veg", "Non-veg Curries"),
    32: ("Hyderabadi Chicken Biryani", "Mains", "Fragrant basmati layered with yogurt-marinated chicken and fried onions", 360, "Milk", "Medium", "Curry", "chicken-biryani", True, "Non-veg", "Rice & Biryani"),
    33: ("Mutton Dum Biryani", "Mains", "Slow-cooked mutton and basmati finished with mint, ghee and whole spices", 460, "Milk", "Medium", "Curry", "mutton-biryani", True, "Non-veg", "Rice & Biryani"),
    34: ("Masala Fish Fry", "Starters", "Fish steaks rubbed with chilli and turmeric, then pan-fried until crisp", 320, "Fish", "Hot", "Snacks", "fish-fry", False, "Non-veg"),
    35: ("Garlic Butter Grilled Prawns", "Starters", "Butterflied shell-on prawns grilled with garlic butter and lemon", 420, "Crustaceans (prawns), milk", "Medium", "Tandoor", "grilled-prawns", False, "Non-veg"),
    36: ("Dal Tadka", "Mains", "Yellow lentils finished with garlic, cumin and dried chilli tempered in ghee", 210, "Milk (ghee), lentils", "Medium", "Curry", "dal-tadka", True, "Veg", "Dal"),
    37: ("Dal Fry", "Mains", "Soft lentils folded into sautéed onions, tomatoes, ginger and coriander", 195, "Lentils", "Medium", "Curry", "dal-fry", True, "Veg", "Dal"),
    38: ("Jeera Rice", "Mains", "Fluffy basmati tossed with toasted cumin seeds and ghee", 160, "Milk (ghee)", "Mild", "Curry", "jeera-rice", False, "Veg", "Rice & Biryani"),
    39: ("Steamed Rice", "Mains", "Plain basmati rice steamed until tender", 120, "Rice", "Mild", "Curry", "steamed-rice", False, "Veg", "Rice & Biryani"),
    40: ("Kadai Paneer", "Mains", "Paneer and bell peppers tossed in a tomato gravy with crushed coriander", 325, "Milk", "Medium", "Curry", "kadai-paneer", True, "Veg", "Bhaji"),
    41: ("Mix Veg", "Mains", "Seasonal vegetables simmered with tomatoes, ginger and toasted spices", 235, "Ask staff about the seasonal vegetable mix", "Medium", "Curry", "mix-veg", True, "Veg", "Bhaji"),
    42: ("Bhindi Masala", "Mains", "Okra sautéed with onions, tomatoes and ground spices", 225, "Ask staff about spice blends", "Medium", "Curry", "bhindi-masala", True, "Veg", "Bhaji"),
    43: ("Bhatti Paneer Tikka", "Starters", "Cream-marinated paneer with whole spices, roasted in the tandoor · 350 g", 315, "Milk, nuts", "Medium", "Tandoor", "bhatti-paneer", False, "Veg"),
    44: ("Bharwan Tandoori Aloo", "Starters", "Stuffed potato barrels with a tandoori masala crust · 260 g", 245, "Nuts", "Medium", "Tandoor", "bharwan-aloo", False, "Veg"),
    45: ("Tandoori Dimsum", "Starters", "Vegetable dumplings finished in the tandoor with a smoky chilli marinade · 210 g", 265, "Wheat, milk, nuts", "Hot", "Tandoor", "tandoori-dimsum", False, "Veg"),
    46: ("Subz Mewa Seekh", "Starters", "Vegetables and dry fruits shaped onto skewers with garam masala and grilled · 180 g", 285, "Milk, nuts, wheat", "Medium", "Tandoor", "subz-seekh", False, "Veg"),
    47: ("Khumb Peshawari", "Starters", "Button mushrooms filled with cheese and bell peppers · 200 g", 295, "Milk", "Mild", "Tandoor", "khumb-peshawari", False, "Veg"),
    48: ("Tandoori Malai Chaap", "Starters", "Soya chaap coated in cream and cheese, then chargrilled · 330 g", 285, "Soy, milk, wheat", "Mild", "Tandoor", "malai-chaap", False, "Veg"),
    49: ("Dahi Ke Kebab Fry", "Starters", "Crumbed yogurt patties fried until golden · 280 g", 260, "Milk, nuts, wheat", "Mild", "Snacks", "dahi-kebab", False, "Veg"),
    50: ("Baingan Bharta", "Mains", "Smoky tandoor-roasted eggplant mashed with charred tomatoes, onions, garlic and coriander", 245, "Ask staff about spice blends", "Medium", "Curry", "baingan-bharta", True, "Veg", "Bhaji"),
    51: ("Malai Kofta", "Mains", "Velvety paneer and potato dumplings simmered in a rich saffron-cashew cream gravy", 330, "Milk, cashews, wheat", "Mild", "Curry", "malai-kofta", True, "Veg", "Bhaji"),
    52: ("Matar Paneer", "Mains", "Cottage cheese cubes and sweet green peas simmered in spiced tomato-onion gravy", 295, "Milk", "Medium", "Curry", "matar-paneer", True, "Veg", "Bhaji"),
    53: ("Shahi Paneer", "Mains", "Soft paneer simmered in a royal creamy gravy of cashews, cardamom and saffron", 340, "Milk, cashews", "Mild", "Curry", "shahi-paneer", True, "Veg", "Bhaji"),
    54: ("Paneer Butter Masala", "Mains", "Charred paneer folded into a silky spiced tomato, butter and fenugreek sauce", 335, "Milk, cashews", "Mild", "Curry", "paneer-butter-masala", True, "Veg", "Bhaji"),
    55: ("Paneer Bhurji", "Mains", "Crumbled fresh cottage cheese sautéed with onions, tomatoes, green chilli and cumin", 290, "Milk", "Medium", "Curry", "paneer-bhurji", True, "Veg", "Bhaji"),
    56: ("Dum Aloo Kashmiri", "Mains", "Baby potatoes braised slowly in yogurt, fennel, ginger and Kashmiri red chilli gravy", 260, "Milk", "Medium", "Curry", "dum-aloo", True, "Veg", "Bhaji"),
    57: ("Aloo Matar", "Mains", "Diced potatoes and tender green peas cooked in a homestyle spiced tomato gravy", 215, "Ask staff about spice blends", "Medium", "Curry", "aloo-matar", True, "Veg", "Bhaji"),
    58: ("Jeera Aloo", "Mains", "Crisp golden baby potatoes tossed with roasted cumin seeds, turmeric, amchur and coriander", 205, "Ask staff about spice blends", "Medium", "Curry", "jeera-aloo", True, "Veg", "Bhaji"),
    59: ("Rajma Masala", "Mains", "Red kidney beans slow-cooked in a thick ginger, garlic and heirloom tomato masala", 240, "Legumes", "Medium", "Curry", "rajma-masala", True, "Veg", "Bhaji"),
    60: ("Methi Malai Matar", "Mains", "Sweet green peas and fragrant fenugreek leaves in a velvety cashew-cream sauce", 285, "Milk, cashews", "Mild", "Curry", "methi-malai-matar", True, "Veg", "Bhaji"),
    61: ("Veg Kolhapuri", "Mains", "Mixed vegetables cooked in a bold roasted coconut, sesame and Kolhapuri chilli masala", 275, "Sesame, coconut", "Hot", "Curry", "veg-kolhapuri", True, "Veg", "Bhaji"),
    62: ("Navratan Korma", "Mains", "Nine seasonal vegetables, paneer and dry fruits in a mild saffron-cashew cream curry", 310, "Milk, cashews, almonds", "Mild", "Curry", "navratan-korma", True, "Veg", "Bhaji"),
    63: ("Mushroom Masala", "Mains", "Button mushrooms cooked with caramelized shallots, tomatoes and roasted whole spices", 280, "Ask staff about spice blends", "Medium", "Curry", "mushroom-masala", True, "Veg", "Bhaji"),
    64: ("Kaju Curry", "Mains", "Ghee-roasted whole cashews simmered in a rich spiced tomato and cream makhani gravy", 355, "Cashews, milk", "Mild", "Curry", "kaju-curry", True, "Veg", "Bhaji"),
    65: ("Pav Bhaji", "Mains", "Mumbai-style spiced vegetable mash finished with butter, served with toasted buttered pav", 220, "Wheat, milk", "Medium", "Snacks", "pav-bhaji", False, "Veg", "Bhaji"),
    66: ("Sarson Ka Saag", "Mains", "Slow-simmered mustard greens tempered with garlic, ginger and cultured white butter", 270, "Milk", "Medium", "Curry", "sarson-saag", True, "Veg", "Bhaji"),
    67: ("Veg Jalfrezi", "Mains", "Stir-fried bell peppers, carrots, beans and paneer tossed in a tangy spiced tomato glaze", 255, "Milk", "Medium", "Curry", "veg-jalfrezi", True, "Veg", "Bhaji"),
    68: ("Dal Panchmel", "Mains", "Five heirloom lentils slow-simmered Rajasthani style with roasted cumin, clove and ghee", 230, "Milk (ghee), lentils", "Medium", "Curry", "dal-panchmel", True, "Veg", "Dal"),
    69: ("Lasooni Dal", "Mains", "Creamy yellow lentils finished with golden caramelized garlic, dried red chilli and ghee tempering", 225, "Milk (ghee), lentils", "Medium", "Curry", "lasooni-dal", True, "Veg", "Dal"),
    70: ("Dal Palak", "Mains", "Toasted toor and moong lentils simmered with fresh garden spinach, garlic and cumin", 235, "Lentils", "Mild", "Curry", "dal-palak", True, "Veg", "Dal"),
    71: ("Chana Dal Tadka", "Mains", "Split Bengal gram cooked tender with ginger, green chilli, bay leaf and toasted cumin", 220, "Milk (ghee), lentils", "Medium", "Curry", "chana-dal", True, "Veg", "Dal"),
    72: ("Moong Dal Fry", "Mains", "Light golden split yellow moong lentils tempered with mustard seeds, hing and curry leaves", 210, "Lentils", "Mild", "Curry", "moong-dal", True, "Veg", "Dal"),
    73: ("Dal Bukhara", "Mains", "Whole black urad lentils simmered overnight with vine-ripened tomato puree, butter and cream", 310, "Milk, lentils", "Mild", "Curry", "dal-bukhara", True, "Veg", "Dal"),
    74: ("Urad Dal Tadka", "Mains", "Creamy split black lentils finished with sizzling ginger juliennes, garlic and whole spices", 225, "Milk (ghee), lentils", "Medium", "Curry", "urad-dal", True, "Veg", "Dal"),
    75: ("Masoor Dal Masala", "Mains", "Red split lentils slow-cooked with caramelized onions, heirloom tomatoes and garam masala", 215, "Lentils", "Medium", "Curry", "masoor-dal", True, "Veg", "Dal"),
    76: ("Amritsari Dal", "Mains", "Rich Punjabi-style split urad and chana dal folded with ginger, butter and fresh coriander", 255, "Milk, lentils", "Medium", "Curry", "amritsari-dal", True, "Veg", "Dal"),
    77: ("Methi Dal", "Mains", "Comforting yellow lentils infused with fragrant fenugreek leaves, garlic and chilli tempering", 230, "Milk (ghee), lentils", "Medium", "Curry", "methi-dal", True, "Veg", "Dal"),
    78: ("Kulfi Falooda", "Desserts & Ice Cream", "Saffron-pistachio malai kulfi layered with rose falooda vermicelli, basil seeds and rabri", 165, "Milk, pistachios, almonds", "Mild", "Drinks", "kulfi-falooda", False, "Veg", "Sweets"),
    79: ("Matka Kulfi", "Desserts & Ice Cream", "Slow-reduced saffron and cardamom cream frozen in a terracotta pot with crushed pistachios", 135, "Milk, pistachios", "Mild", "Drinks", "matka-kulfi", False, "Veg", "Sweets"),
    80: ("Shahi Tukda", "Desserts & Ice Cream", "Ghee-crisped brioche soaked in saffron syrup, crowned with thick rabri and slivered almonds", 155, "Wheat, milk, almonds, pistachios", "Mild", "Curry", "shahi-tukda", False, "Veg", "Sweets"),
    81: ("Kesar Kheer", "Desserts & Ice Cream", "Creamy slow-simmered basmati rice pudding infused with saffron, cardamom, cashews and raisins", 125, "Milk, cashews", "Mild", "Curry", "kheer", False, "Veg", "Sweets"),
    82: ("Moong Dal Halwa", "Desserts & Ice Cream", "Rich roasted yellow lentil halwa slow-cooked in desi ghee with khoya, cardamom and nuts", 160, "Milk, lentils, almonds, cashews", "Mild", "Curry", "moong-dal-halwa", False, "Veg", "Sweets"),
    83: ("Kesar Rasgulla", "Desserts & Ice Cream", "Two spongy cottage cheese dumplings poached in delicate saffron and rosewater syrup", 110, "Milk", "Mild", "Curry", "rasgulla", False, "Veg", "Sweets"),
    84: ("Kaju Katli", "Desserts & Ice Cream", "Silky diamond-cut cashew fudge finished with green cardamom and edible silver leaf", 175, "Cashews", "Mild", "Snacks", "kaju-katli", False, "Veg", "Sweets"),
    85: ("Rabri Malpua", "Desserts & Ice Cream", "Crisp caramelized saffron pancakes soaked in syrup and served with chilled cardamom rabri", 150, "Wheat, milk, pistachios", "Mild", "Snacks", "malpua", False, "Veg", "Sweets"),
    86: ("Kalakand", "Desserts & Ice Cream", "Slow-reduced milk cake scented with green cardamom and topped with roasted pistachios", 140, "Milk, pistachios", "Mild", "Snacks", "kalakand", False, "Veg", "Sweets"),
    87: ("Mishti Doi", "Desserts & Ice Cream", "Bengali caramelized sweet yogurt set in clay cups with toasted pistachio crumble", 120, "Milk, pistachios", "Mild", "Drinks", "mishti-doi", False, "Veg", "Sweets"),
    88: ("Belgian Dark Chocolate Ice Cream", "Desserts & Ice Cream", "Velvety 70% Belgian dark chocolate churned into a rich gelato scoop with cocoa nibs", 145, "Milk", "Mild", "Drinks", "chocolate-ice-cream", False, "Veg", "Ice Cream"),
    89: ("Madagascar Vanilla Bean Ice Cream", "Desserts & Ice Cream", "Slow-churned vanilla bean ice cream speckled with real Madagascar vanilla pods", 125, "Milk", "Mild", "Drinks", "vanilla-ice-cream", False, "Veg", "Ice Cream"),
    90: ("Alphonso Mango Ice Cream", "Desserts & Ice Cream", "Sun-ripened Ratnagiri Alphonso mango puree folded into silky fresh dairy cream", 140, "Milk", "Mild", "Drinks", "mango-ice-cream", False, "Veg", "Ice Cream"),
    91: ("Roasted Pistachio Ice Cream", "Desserts & Ice Cream", "Artisanal Iranian pistachio ice cream finished with toasted pistachio crumble", 155, "Milk, pistachios", "Mild", "Drinks", "pistachio-ice-cream", False, "Veg", "Ice Cream"),
    92: ("Kesar Pista Ice Cream", "Desserts & Ice Cream", "Fragrant Kashmiri saffron ice cream studded with roasted pistachios and slivered almonds", 155, "Milk, pistachios, almonds", "Mild", "Drinks", "kesar-pista-ice-cream", False, "Veg", "Ice Cream"),
    93: ("Fresh Strawberry Ice Cream", "Desserts & Ice Cream", "Mahabaleshwar strawberries folded into sweet cream with berry compote swirl", 135, "Milk", "Mild", "Drinks", "strawberry-ice-cream", False, "Veg", "Ice Cream"),
    94: ("Butterscotch Crunch Ice Cream", "Desserts & Ice Cream", "Golden caramelized brown-butter ice cream layered with crisp cashew praline brittle", 135, "Milk, cashews", "Mild", "Drinks", "butterscotch-ice-cream", False, "Veg", "Ice Cream"),
    95: ("Cookies & Cream Ice Cream", "Desserts & Ice Cream", "Sweet vanilla bean cream loaded with crushed dark chocolate wafer cookies", 145, "Milk, wheat", "Mild", "Drinks", "cookies-cream-ice-cream", False, "Veg", "Ice Cream"),
    96: ("Salted Caramel Ice Cream", "Desserts & Ice Cream", "Burnt-sugar caramel ice cream balanced with sea salt flakes and caramel ribbon", 150, "Milk", "Mild", "Drinks", "caramel-ice-cream", False, "Veg", "Ice Cream"),
    97: ("Roasted Hazelnut Gelato", "Desserts & Ice Cream", "Piedmont roasted hazelnut praline churned into silky Italian-style gelato", 165, "Milk, hazelnuts", "Mild", "Drinks", "hazelnut-ice-cream", False, "Veg", "Ice Cream"),
    98: ("Mint Chocolate Chip Ice Cream", "Desserts & Ice Cream", "Cool garden-mint ice cream flecked with crisp dark chocolate shavings", 140, "Milk", "Mild", "Drinks", "mint-choco-ice-cream", False, "Veg", "Ice Cream"),
    99: ("Sizzling Brownie with Ice Cream", "Desserts & Ice Cream", "Warm fudge walnut brownie on a hot platter with vanilla scoop and molten chocolate", 215, "Wheat, milk, walnuts", "Mild", "Snacks", "sizzling-brownie", False, "Veg", "Brownies"),
    100: ("Belgian Dark Chocolate Brownie", "Desserts & Ice Cream", "Rich crackly-top Belgian dark chocolate fudge brownie served warm with chocolate drizzle", 155, "Wheat, milk", "Mild", "Snacks", "fudge-brownie", False, "Veg", "Brownies"),
    101: ("Roasted Walnut Brownie", "Desserts & Ice Cream", "Gooey dark cocoa brownie studded with toasted Kashmiri walnuts", 165, "Wheat, milk, walnuts", "Mild", "Snacks", "walnut-brownie", False, "Veg", "Brownies"),
    102: ("Nutella Hazelnut Brownie", "Desserts & Ice Cream", "Warm fudge brownie swirled with creamy Nutella and crushed roasted hazelnuts", 185, "Wheat, milk, hazelnuts", "Mild", "Snacks", "nutella-brownie", False, "Veg", "Brownies"),
    103: ("Salted Caramel Brownie", "Desserts & Ice Cream", "Dense espresso-chocolate brownie ribboned with sea-salt caramel glaze", 175, "Wheat, milk", "Mild", "Snacks", "caramel-brownie", False, "Veg", "Brownies"),
    104: ("Molten Chocolate Lava Brownie", "Desserts & Ice Cream", "Warm chocolate cake-brownie with a molten dark ganache center and vanilla cream", 195, "Wheat, milk", "Mild", "Snacks", "lava-brownie", False, "Veg", "Brownies"),
    105: ("Hot Fudge Sundae", "Desserts & Ice Cream", "Double vanilla bean and chocolate scoops layered with hot fudge, roasted nuts and cherry", 180, "Milk, cashews", "Mild", "Drinks", "hot-fudge-sundae", False, "Veg", "Ice Cream"),
    106: ("Himalayan Natural Mineral Water", "Drinks", "Chilled still natural mountain mineral water served in a 750 ml glass bottle", 45, "None", "Mild", "Drinks", "mineral-water", False, "Veg", "Water"),
    107: ("Sparkling Mineral Water", "Drinks", "Crisp effervescent sparkling spring water served over ice with a fresh lime wedge", 95, "None", "Mild", "Drinks", "sparkling-water", False, "Veg", "Water"),
    108: ("Fresh Lime Soda", "Drinks", "Freshly squeezed Kagzi lime over chilled soda water with black salt and mint", 80, "None", "Mild", "Drinks", "lime-soda", False, "Veg", "Water"),
    109: ("Masala Jeera Sparkler", "Drinks", "Sparkling water infused with roasted cumin, rock salt, mint and tangy lime", 85, "None", "Mild", "Drinks", "jeera-soda", False, "Veg", "Water"),
    110: ("Belgian Chocolate Shake", "Drinks", "Thick velvety Belgian cocoa and dark chocolate ice cream blended with chilled milk", 175, "Milk", "Mild", "Drinks", "chocolate-shake", False, "Veg", "Shakes"),
    111: ("Oreo Cookies & Cream Shake", "Drinks", "Crushed dark chocolate cookies spun with vanilla bean ice cream and whipped cream", 170, "Milk, wheat", "Mild", "Drinks", "oreo-shake", False, "Veg", "Shakes"),
    112: ("Alphonso Mango Thick Shake", "Drinks", "Rich Ratnagiri Alphonso mango puree blended with vanilla cream and saffron", 165, "Milk", "Mild", "Drinks", "mango-shake", False, "Veg", "Shakes"),
    113: ("Strawberry Cream Shake", "Drinks", "Fresh Mahabaleshwar strawberries blended with strawberry ice cream and cream", 165, "Milk", "Mild", "Drinks", "strawberry-shake", False, "Veg", "Shakes"),
    114: ("Classic Cold Coffee Shake", "Drinks", "Double-shot espresso shaken with vanilla ice cream, chocolate drizzle and froth", 155, "Milk", "Mild", "Drinks", "cold-coffee", False, "Veg", "Shakes"),
    115: ("Classic Virgin Mint Mojito", "Drinks", "Muddled garden mint leaves, fresh lime juice, cane syrup and sparkling club soda", 145, "None", "Mild", "Drinks", "virgin-mojito", False, "Veg", "Mojitos"),
    116: ("Watermelon Mint Mojito", "Drinks", "Pressed fresh watermelon juice muddled with lime, mint leaves and crushed ice", 155, "None", "Mild", "Drinks", "watermelon-mojito", False, "Veg", "Mojitos"),
    117: ("Green Apple Mojito", "Drinks", "Crisp green apple cooler balanced with lime, fresh mint and sparkling fizz", 155, "None", "Mild", "Drinks", "green-apple-mojito", False, "Veg", "Mojitos"),
    118: ("Blue Curacao Lagoon Mojito", "Drinks", "Zesty citrus blue curacao refresher with mint sprigs, lemon wheels and soda", 160, "None", "Mild", "Drinks", "blue-mojito", False, "Veg", "Mojitos"),
    119: ("Spiced Mango Mint Mojito", "Drinks", "Alphonso mango nectar muddled with mint, lime, chaat spice rim and sparkling water", 160, "None", "Mild", "Drinks", "mango-mojito", False, "Veg", "Mojitos"),
    120: ("Artisan Cappuccino", "Drinks", "Double espresso topped with silky steamed microfoam and dusted cocoa", 130, "Milk", "Mild", "Drinks", "cappuccino", False, "Veg", "Tea & Coffee"),
    121: ("Cafe Latte", "Drinks", "Smooth single-origin espresso poured over velvety steamed milk", 135, "Milk", "Mild", "Drinks", "cafe-latte", False, "Veg", "Tea & Coffee"),
    122: ("Iced Americano", "Drinks", "Chilled double-shot espresso poured over crystal ice and filtered water", 120, "None", "Mild", "Drinks", "iced-americano", False, "Veg", "Tea & Coffee"),
    123: ("Kashmiri Saffron Kahwa", "Drinks", "Fragrant green tea brewed with Kashmiri saffron, cardamom, cinnamon and almonds", 115, "Almonds", "Mild", "Drinks", "kashmiri-kahwa", False, "Veg", "Tea & Coffee"),
    124: ("Lemon Iced Tea", "Drinks", "Chilled Assam black tea shaken with fresh lemon juice, mint and light cane syrup", 110, "None", "Mild", "Drinks", "iced-tea", False, "Veg", "Tea & Coffee"),
    125: ("Darjeeling Green Tea", "Drinks", "Delicate first-flush Himalayan green tea served steeped with honey on the side", 90, "None", "Mild", "Drinks", "green-tea", False, "Veg", "Tea & Coffee"),
    126: ("Butter Tandoori Roti", "Mains", "Crisp clay-oven whole-wheat flatbread brushed with cultured butter", 45, "Wheat, milk", "Mild", "Tandoor", "tandoori-roti", False, "Veg", "Chapati & Paratha"),
    127: ("Flaky Laccha Paratha", "Mains", "Multi-layered crisp whole-wheat paratha brushed with desi ghee", 85, "Wheat, milk", "Mild", "Tandoor", "laccha-paratha", False, "Veg", "Chapati & Paratha"),
    128: ("Gobi Paratha", "Mains", "Whole-wheat flatbread stuffed with spiced grated cauliflower, ginger and coriander", 95, "Wheat, milk", "Medium", "Tandoor", "gobi-paratha", False, "Veg", "Chapati & Paratha"),
    129: ("Paneer Stuffed Paratha", "Mains", "Golden griddle paratha filled with spiced cottage cheese, green chilli and herbs", 115, "Wheat, milk", "Medium", "Tandoor", "paneer-paratha", False, "Veg", "Chapati & Paratha"),
    130: ("Amritsari Masala Kulcha", "Mains", "Tandoor-baked leavened bread stuffed with spiced potatoes, onions and herbs", 105, "Wheat, milk", "Medium", "Tandoor", "masala-kulcha", False, "Veg", "Chapati & Paratha"),
    131: ("Cheese Chilli Naan", "Mains", "Soft tandoor naan stuffed with melted mozzarella, green chilli and garlic butter", 120, "Wheat, milk", "Medium", "Tandoor", "cheese-naan", False, "Veg", "Chapati & Paratha"),
    132: ("Roasted Garlic & Herb Bread", "Breads", "Crisp toasted artisanal baguette slices brushed with confit garlic butter and parsley", 145, "Wheat, milk", "Mild", "Tandoor", "garlic-bread", False, "Veg"),
    133: ("Pull-Apart Cheesy Garlic Bread", "Breads", "Warm crusty loaf baked with molten mozzarella, roasted garlic butter and oregano", 185, "Wheat, milk", "Mild", "Tandoor", "cheesy-garlic-bread", False, "Veg"),
    134: ("Chilli Cheese Garlic Toast", "Breads", "Golden sourdough slices topped with blistered green chilli, garlic confit and cheddar", 165, "Wheat, milk", "Medium", "Tandoor", "chilli-garlic-bread", False, "Veg"),
    135: ("Herb Focaccia with Olive Oil", "Breads", "Warm rosemary and sea-salt focaccia served with cold-pressed olive oil and balsamic", 160, "Wheat", "Mild", "Tandoor", "herb-focaccia", False, "Veg"),
    136: ("Bruschetta Al Pomodoro", "Breads", "Charred garlic sourdough crostini topped with heirloom tomatoes, basil and olive oil", 175, "Wheat", "Mild", "Snacks", "bruschetta", False, "Veg"),
    137: ("Truffle Parmesan Garlic Knots", "Breads", "Warm oven-baked brioche knots glazed in roasted garlic-herb butter and parmesan", 170, "Wheat, milk", "Mild", "Tandoor", "garlic-knots", False, "Veg"),
}
MENU_SECTIONS = {}
for category in ("Starters", "Mains", "Breads", "Drinks", "Desserts & Ice Cream"):
    for dish_id, dish in MENU.items():
        if dish[1] == category:
            section = dish[10] if len(dish) > 10 else category
            MENU_SECTIONS.setdefault(section, {})[dish_id] = dish

DISH_PHOTOS = {dish[0]: dish[7] for dish in MENU.values()}
DISH_PHOTOS["Mango Lassi (meal deal)"] = DISH_PHOTOS["Mango Lassi"]
REWARDS = {8: 100, 24: 150, 9: 200, 5: 200}
for reward_id in REWARDS:
    DISH_PHOTOS[MENU[reward_id][0] + " (reward)"] = MENU[reward_id][7]

STATIONS = ("Tandoor", "Curry", "Drinks", "Snacks")
METHODS = ("Cash", "UPI", "Bank transfer", "Card", "Apple Pay", "Google Pay")
REASONS = ("Call waiter", "Water", "Napkins", "Bill")
ETA = 12 * 60
DEAL_PRICE = 99
GAME_BONUS = 20
WIN_SCORE = 60
TIPS = (0, 5, 10, 15)
CARD_CAP = 200


def bill_share(amount, split, part):
    return amount // split + int(part <= amount % split)


def card_saving(food, split, part, payments):
    # Round once on cumulative card-paid food. Pending shares reserve their
    # savings too, so requests from different phones cannot exceed one cap.
    prior = sum(bill_share(food, split, p["part"]) for p in payments
                if p["method"] == "Card" and p["discount"] > 0)
    used = sum(p["discount"] for p in payments)
    eligible = prior + bill_share(food, split, part)
    return max(0, min(CARD_CAP, (eligible + 5) // 10) - used)


QUIZ = (
    ("Which spice gives many curries their golden color?", ("Cumin", "Turmeric", "Cardamom"), 1),
    ("Which spice is the dried stigma of a crocus?", ("Saffron", "Clove", "Nutmeg"), 0),
    ("What gives black pepper its characteristic heat?", ("Vanillin", "Menthol", "Piperine"), 2),
    ("Which spice is commonly used in masala chai?", ("Sumac", "Green cardamom", "Saffron"), 1),
    ("Which spice is made from the inner bark of a tree?", ("Cinnamon", "Fenugreek", "Coriander"), 0),
)

GAME_NAMES = {"pairs": "Menu Match", "duel": "Tic-Tac-Toe", "photo": "Guess the Dish",
              "echo": "Kitchen Echo", "words": "Word Scramble", "quiz": "Spice Trivia"}


def game_points(game, seed, moves):
    """Replay the round using the same seeded shuffle as games.js. Never accept a points field."""
    if type(seed) is not int or not 0 <= seed < 2**32 or not isinstance(moves, list):
        abort(400)

    def draw(limit):
        nonlocal seed
        seed = (1664525 * seed + 1013904223) % (2**32)
        return seed * limit // (2**32)

    def shuffled(values):
        result = list(values)
        for i in range(len(result) - 1, 0, -1):
            j = draw(i + 1)
            result[i], result[j] = result[j], result[i]
        return result

    if game == "words" and len(moves) == 5:
        words = shuffled(["PANEER", "SAMOSA", "JALEBI", "BIRYANI", "KULFI", "LASSI", "NAAN", "MASALA"])
        if any(answer not in ("", word) for answer, word in zip(moves, words)):
            abort(400)
        return 20 * sum(bool(answer) for answer in moves)
    if not all(type(n) is int for n in moves):
        abort(400)
    if game == "photo" and len(moves) == 5 and all(0 <= n < 9 for n in moves):
        return 20 * sum(x == y for x, y in zip(moves, shuffled(range(9))))
    if game == "pairs" and len(moves) % 2 == 0:
        deck = shuffled(shuffled(range(9))[:6] * 2)
        found = set()
        for a, b in zip(moves[::2], moves[1::2]):
            if not (0 <= a < 12 and 0 <= b < 12) or a == b or found.intersection((a, b)):
                abort(400)
            if deck[a] == deck[b]:
                found.update((a, b))
        if len(found) == 12:
            return max(10, 100 - 4 * (len(moves) // 2 - 6))
    if game == "echo" and all(0 <= n < 4 for n in moves):
        pattern = []
        pos = 0
        for level in range(8):
            pattern.append(draw(4))
            for expected in pattern:
                if pos >= len(moves):
                    abort(400)
                pos += 1
                if moves[pos-1] != expected:
                    if pos != len(moves):
                        abort(400)
                    return (level * 100 + 4) // 8
        if pos == len(moves):
            return 100
    if game == "duel" and 6 <= len(moves) <= 10 and moves[0] in (0, 1):
        solo, cells = moves[0], [0]*9
        lines = ((0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6))

        def kitchen():
            for mark in (2, 1):
                for line in lines:
                    values = [cells[j] for j in line]
                    if values.count(mark) == 2 and 0 in values:
                        return line[values.index(0)]
            return next(j for j in [4, *shuffled([0,2,6,8]), 1,3,5,7] if not cells[j])

        for i, square in enumerate(moves[1:], 1):
            if not 0 <= square < 9 or cells[square] or (solo and i % 2 == 0 and square != kitchen()):
                abort(400)
            mark = 1 if i % 2 else 2
            cells[square] = mark
            if any(all(cells[n] == mark for n in line) for line in lines):
                if i != len(moves)-1:
                    abort(400)
                return (100 if mark == 1 else 0) if solo else 50
        if all(cells):
            return 50
    abort(400, "Incomplete game.")


SCHEMA = """
CREATE TABLE IF NOT EXISTS staff_sessions(
    digest TEXT PRIMARY KEY, expires BIGINT NOT NULL, last_seen BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS staff_browsers(
    digest TEXT PRIMARY KEY, recipient_hash TEXT NOT NULL, expires BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS staff_attempts(
    nonce TEXT PRIMARY KEY, stamp BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS staff_login_codes(
    challenge TEXT PRIMARY KEY, verifier TEXT NOT NULL, issued BIGINT NOT NULL,
    attempts INTEGER NOT NULL, upgrade INTEGER NOT NULL, recipient_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS staff_resets(
    digest TEXT PRIMARY KEY, requested BIGINT NOT NULL, recipient_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tables(id INTEGER PRIMARY KEY, token TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS visits(id INTEGER PRIMARY KEY, table_id INTEGER NOT NULL REFERENCES tables(id),
    opened INTEGER NOT NULL, closed INTEGER, split INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS active_visit ON visits(table_id) WHERE closed IS NULL;
CREATE TABLE IF NOT EXISTS table_codes(
    visit_id INTEGER PRIMARY KEY REFERENCES visits(id), code TEXT NOT NULL,
    expires BIGINT NOT NULL, failures INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS table_devices(
    device TEXT PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visits(id), expires BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS devices_by_visit ON table_devices(visit_id);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visits(id),
    status TEXT NOT NULL DEFAULT 'New', guests INTEGER NOT NULL, created INTEGER NOT NULL, sent INTEGER,
    request_id TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id),
    dish TEXT NOT NULL, size TEXT NOT NULL, spice TEXT NOT NULL, notes TEXT NOT NULL, qty INTEGER NOT NULL,
    unit INTEGER NOT NULL, station TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tickets(order_id INTEGER NOT NULL REFERENCES orders(id), station TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Queued', changed INTEGER NOT NULL, PRIMARY KEY(order_id,station));
CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visits(id),
    reason TEXT NOT NULL, created INTEGER NOT NULL, assigned INTEGER, arrived INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS active_call ON calls(visit_id,reason) WHERE arrived IS NULL;
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visits(id),
    part INTEGER NOT NULL, amount INTEGER NOT NULL, method TEXT NOT NULL, confirmed INTEGER,
    payer TEXT NOT NULL DEFAULT '', discount INTEGER NOT NULL DEFAULT 0, UNIQUE(visit_id, part));
CREATE TABLE IF NOT EXISTS tips(visit_id INTEGER PRIMARY KEY REFERENCES visits(id), percent INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS members(id TEXT PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS order_members(order_id INTEGER PRIMARY KEY REFERENCES orders(id),
    member_id TEXT NOT NULL REFERENCES members(id), awarded INTEGER NOT NULL DEFAULT 0, redeemed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS game_rewards(
    visit_id INTEGER NOT NULL REFERENCES visits(id), member_id TEXT NOT NULL REFERENCES members(id),
    game TEXT NOT NULL, bonus INTEGER NOT NULL CHECK(bonus>0),
    PRIMARY KEY(visit_id,member_id,game));
CREATE TABLE IF NOT EXISTS game_bests(
    visit_id INTEGER NOT NULL REFERENCES visits(id), member_id TEXT NOT NULL REFERENCES members(id),
    game TEXT NOT NULL, points INTEGER NOT NULL CHECK(points BETWEEN 0 AND 100),
    PRIMARY KEY(visit_id,member_id,game));
CREATE TABLE IF NOT EXISTS quiz_answers(visit_id INTEGER NOT NULL REFERENCES visits(id), member_id TEXT NOT NULL REFERENCES members(id),
    round INTEGER NOT NULL, nickname TEXT NOT NULL, correct INTEGER NOT NULL, PRIMARY KEY(visit_id,member_id,round));
CREATE TABLE IF NOT EXISTS reviews(visit_id INTEGER PRIMARY KEY REFERENCES visits(id),
    stars INTEGER NOT NULL, note TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS guest_records(
    visit_id INTEGER NOT NULL REFERENCES visits(id), member_id TEXT NOT NULL REFERENCES members(id),
    guest_name TEXT NOT NULL DEFAULT '', mobile TEXT NOT NULL DEFAULT '', created BIGINT NOT NULL,
    stars INTEGER CHECK(stars BETWEEN 1 AND 5), note TEXT NOT NULL DEFAULT '', reviewed BIGINT,
    PRIMARY KEY(visit_id, member_id));
CREATE INDEX IF NOT EXISTS recent_food_reviews ON guest_records(reviewed);
CREATE INDEX IF NOT EXISTS orders_by_visit ON orders(visit_id, id);
CREATE INDEX IF NOT EXISTS orders_by_time ON orders(created);
CREATE INDEX IF NOT EXISTS items_by_order ON items(order_id, id);
CREATE INDEX IF NOT EXISTS calls_by_visit ON calls(visit_id, id);
CREATE INDEX IF NOT EXISTS payments_by_confirmation ON payments(confirmed);
CREATE INDEX IF NOT EXISTS visits_by_table ON visits(table_id, id);
"""


@lru_cache(maxsize=1)
def restaurant_ipv4(refresh_interval):
    """Prefer an active Wi-Fi adapter on Windows. Cache discovery for one minute."""
    try:
        if os.name == "nt":
            script = """
                $adapters = [Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()
                $online = $adapters | Where-Object { $_.OperationalStatus -eq 'Up' }
                foreach ($kind in 'Wireless80211','Ethernet') {
                    foreach ($adapter in $online) {
                        if ($adapter.NetworkInterfaceType -ne $kind) { continue }
                        foreach ($address in $adapter.GetIPProperties().UnicastAddresses) {
                            if ($address.Address.AddressFamily -eq 'InterNetwork' -and
                                $address.Address.IPAddressToString -notlike '169.254.*') {
                                $address.Address.IPAddressToString
                                exit
                            }
                        }
                    }
                }
            """
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, text=True, timeout=5, check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            address = IPv4Address(result.stdout.strip())
        else:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
                # UDP connect selects a local route without transmitting a packet.
                route.connect(("192.0.2.1", 9))
                address = IPv4Address(route.getsockname()[0])
        if not (address.is_loopback or address.is_unspecified or address.is_link_local):
            return str(address)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def strong_password(value):
    normalized = value.strip().casefold()
    return (15 <= len(value.strip()) and len(value) <= 256
            and len(set(normalized)) >= 5
            and normalized not in ("1234567890" * 27)
            and normalized not in {"password12345678", "saffronhouse123", "saffronhouse1234"})


def coordinates(form):
    lat, lon = float(form["latitude"]), float(form["longitude"])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError
    return lat, lon


def location_matches(zone, form, now):
    """Require the reported uncertainty circle to fit inside the dining area."""
    try:
        lat, lon = coordinates(form)
        accuracy = float(form["accuracy"])
        age = now - float(form["located_at"]) / 1000
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    if not (0 < accuracy <= 50 and -15 <= age <= 60):
        return False
    home = math.radians(zone["latitude"])
    here = math.radians(lat)
    half_delta = math.radians(lon - zone["longitude"]) / 2
    a = math.sin((here - home) / 2)**2 + math.cos(here) * math.cos(home) * math.sin(half_delta)**2
    distance = 12742000 * math.asin(math.sqrt(min(1, a)))
    return distance + accuracy <= zone["radius"]


def send_staff_code(address, code):
    payload = {
        "from": os.getenv("STAFF_MAIL_FROM", "Saffron House <onboarding@resend.dev>"),
        "to": [address],
        "subject": "Saffron House staff sign-in code",
        "text": (f"Your Saffron House sign-in code is {code}. It expires in 5 minutes. "
                 "Enter it only on the staff sign-in page. Never share it. "
                 "If you did not sign in, change your staff password immediately.")
    }
    message = Request("https://api.resend.com/emails", data=dumps(payload).encode(),
                      headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"],
                               "Content-Type": "application/json", "User-Agent": "SaffronHouse/1.0"})
    with urlopen(message, timeout=12) as response:
        if not 200 <= response.status < 300 or not loads(response.read()).get("id"):
            raise OSError("Email provider did not accept the message")


def create_app(database=None, announce=False):
    app = Flask(__name__)
    hash_slots = BoundedSemaphore(2)
    app.config.update(
        DATABASE=str(database or os.environ.get("RESTAURANT_DB", ROOT / "restaurant.sqlite3")),
        MAX_CONTENT_LENGTH=32 * 1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("RESTAURANT_HTTPS") == "1",
        MAX_FORM_PARTS=50, MAX_FORM_MEMORY_SIZE=32 * 1024,
    )
    if app.config["SESSION_COOKIE_SECURE"]:
        hosts = [urlsplit(os.getenv(key, "")).hostname for key in ("RESTAURANT_PUBLIC_URL", "RENDER_EXTERNAL_URL")]
        if any(hosts):
            app.config["TRUSTED_HOSTS"] = [host for host in hosts if host]

    postgres_url = os.environ.get("DATABASE_URL") if database is None else None
    def busy_response(error):
        app.logger.warning("Temporary database unavailability (%s)", type(error).__name__)
        return Response("Service temporarily busy. Check your orders before retrying in a few seconds.",
                        status=503, mimetype="text/plain", headers={"Retry-After": "5"})

    if postgres_url:
        from postgres_store import make_pool, PostgresStore, TRANSIENT_ERRORS
        pool = app.extensions["postgres_pool"] = make_pool(postgres_url)
        for error in TRANSIENT_ERRORS:
            app.register_error_handler(error, busy_response)

    @app.errorhandler(sqlite3.OperationalError)
    def sqlite_busy(error):
        if getattr(error, "sqlite_errorcode", 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            return busy_response(error)
        raise error
    # The Render service runs a single threaded-pool Waitress process. Each demo
    # has a private in-memory database. Never fall back to live data on expiry.
    shared = bool(postgres_url and os.getenv("VERCEL") == "1")
    test_mail = shared and os.getenv("VERCEL_ENV") == "preview"
    demos = {}
    demo_lock = Lock()
    demo_views = {"customers", "guest", "guest_action", "game_standings", "floor",
                  "staff_action", "payment_desk", "receipt", "reward_desk", "customer_desk", "customer_export", "exit_demo",
                  "pair_phone", "join_phone"}

    def db():
        if g.get("demo"):
            return g.practice_db
        if postgres_url and "db" not in g:
            g.db = PostgresStore(pool, starting=g.get("starting", False))

        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"], isolation_level=None)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
            g.db.execute("PRAGMA busy_timeout=5000")
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        if g.pop("practice_tx", None):
            g.db.rollback()
        if shared and g.get("practice_db") is not None:
            g.pop("practice_db").close()
        if g.pop("demo_locked", False):
            demo_lock.release()
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    def one(sql, args=()):
        return db().execute(sql, args).fetchone()

    def all_rows(sql, args=()):
        return db().execute(sql, args).fetchall()

    @contextmanager
    def write():
        connection = db()
        try:
            if postgres_url and not g.get("demo"):
                connection.execute("BEGIN")
                if not g.get("starting"):
                    connection.execute("SET LOCAL lock_timeout = '5s'")
                    connection.execute("SET LOCAL statement_timeout = '10s'")
                connection.execute("SELECT pg_advisory_xact_lock(713592)")
            else:
                connection.execute("BEGIN IMMEDIATE")
            # Recheck after acquiring the write lock. A password change or
            # remote sign-out may have revoked a queued staff request.
            if g.get("staff_key") and not g.get("demo"):
                stamp = int(time())
                if not one("SELECT 1 FROM staff_sessions WHERE digest=? AND expires>? AND last_seen>?",
                           (g.staff_key, stamp, stamp - 1800)):
                    abort(403, "Staff session ended. Sign in again.")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise

    if postgres_url and os.getenv("VERCEL") == "1":
        # A release task initializes the schema before the first invocation.
        app.secret_key = os.environ["SAFFRON_SESSION_SECRET"]
        if len(app.secret_key) < 32:
            raise RuntimeError("Missing session signing key")
    else:
        with app.app_context():
            g.starting = True
            if not postgres_url:
                db().execute("PRAGMA journal_mode=WAL")
                db().executescript(SCHEMA)
            with write() as conn:
                if postgres_url:
                    conn.initialize(SCHEMA)
                elif "payer" not in {column["name"] for column in conn.execute("PRAGMA table_info(payments)")}:
                    conn.execute("ALTER TABLE payments ADD COLUMN payer TEXT NOT NULL DEFAULT ''")
                if not postgres_url and "discount" not in {col["name"] for col in conn.execute("PRAGMA table_info(payments)")}:
                    conn.execute("ALTER TABLE payments ADD COLUMN discount INTEGER NOT NULL DEFAULT 0")
                conn.execute("INSERT INTO settings VALUES('secret',?) ON CONFLICT DO NOTHING", (secrets.token_hex(32),))
                app.secret_key = one("SELECT value FROM settings WHERE key='secret'")["value"]
                if conn.execute("INSERT INTO settings VALUES('staff_otp_v1','enabled') ON CONFLICT DO NOTHING").rowcount:
                    conn.execute("DELETE FROM staff_sessions")
                if not one("SELECT 1 FROM settings WHERE key='password'"):
                    supplied = os.environ.get("RESTAURANT_PASSWORD")
                    if announce or supplied:
                        password = supplied or secrets.token_urlsafe(12)
                        conn.execute("INSERT INTO settings VALUES('password',?)", (generate_password_hash(password),))
                        if not supplied:
                            print(f"First-run staff password: {password}", flush=True)
                if not one("SELECT 1 FROM tables"):
                    conn.executemany("INSERT INTO tables VALUES(?,?)", [(i, secrets.token_urlsafe(12)) for i in range(1, 7)])

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        if g.get("demo"):
            return digest(session["csrf"] + g.demo)
        return session["csrf"]

    def end_staff_session():
        token = session.pop("staff_token", None)
        if token:
            if shared:
                db().execute("DELETE FROM practice_sessions WHERE owner_key=?", (digest(token),))
            with demo_lock:
                previous = demos.pop(digest(token), None)
                if previous:
                    previous[1].close()
            db().execute("DELETE FROM staff_sessions WHERE digest=?", (digest(token),))
        for field in ("staff", "staff_version", "upgrade_password", "email_verified", "browser_reference"):
            session.pop(field, None)

    def start_staff_session(conn, upgrade=False, deadline=None):
        now = int(time())
        conn.execute("DELETE FROM staff_sessions WHERE expires<=? OR last_seen<=?", (now, now - 1800))
        token = secrets.token_urlsafe(32)
        expires = now + (600 if upgrade else 28800)
        if deadline is not None:
            expires = min(expires, deadline)
        conn.execute("INSERT INTO staff_sessions VALUES(?,?,?)", (digest(token), expires, now))
        identity = member_id()
        session.clear()
        session.update(member=identity, staff=True, staff_token=token, upgrade_password=upgrade,
                       email_verified=digest(recovery_email()))
        csrf_token()

    @app.before_request
    def protect():
        if shared and not test_mail and request.endpoint != "static":
            # The DB role also enforces this during cutover and rollback.
            if not one("SELECT has_table_privilege(current_user,'public.orders','INSERT') AS enabled")["enabled"]:
                return Response("Ordering is paused during maintenance.", status=503,
                                headers={"Retry-After": "60"}, mimetype="text/plain")
        demo_id = (request.view_args or {}).pop("demo_id", None)
        if request.method == "POST":
            # Check browser-provided provenance as well as the session token.
            origin = request.headers.get("Origin")
            if (request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site")
                    or (origin is not None and origin != request.host_url.rstrip("/"))):
                abort(403, "Submit this form from Saffron House.")
            if request.content_length and request.mimetype != "application/x-www-form-urlencoded":
                abort(415)
            if len(request.form) > 50 or any(len(values) != 1 for _, values in request.form.lists()):
                abort(400, "Invalid form fields.")
            expected = session.get("csrf")
            if demo_id and expected:
                expected = digest(expected + demo_id)
            supplied = request.form.get("csrf", "")
            if not expected or not supplied.isascii() or not secrets.compare_digest(supplied, expected):
                abort(400, "This form expired. Reload the page and try again.")
            if any("\x00" in v for _, v in request.form.items(multi=True)):
                abort(400)
        if demo_id and (request.endpoint == "join_phone" or (
                session.get("paired_demo") == demo_id and
                request.endpoint in ("guest", "guest_action", "game_standings"))):
            return open_phone_demo(demo_id)
        if not demo_id and request.endpoint in ("home", "customers", "guest", "guest_action", "login"):
            end_staff_session()
        if demo_id or request.endpoint not in (None, "static", "home", "customers", "guest", "guest_action",
                                    "game_standings", "login", "verify_login", "forgot_password", "reset_staff_password"):
            now = int(time())
            token = session.get("staff_token")
            key = digest(token) if token else None
            # The browser cookie is scoped to /ops. Demo dashboards can use its
            # digest for display only, never to authorize a password-only login.
            reference = session.get("browser_reference") if demo_id else browser_key()
            active = key and one("""SELECT s.last_seen, b.expires AS verified_until
                                    FROM staff_sessions s
                                    LEFT JOIN staff_browsers b ON b.digest=? AND b.recipient_hash=?
                                    WHERE s.digest=? AND s.expires>? AND s.last_seen>?""",
                                 (reference, digest(recovery_email()), key, now, now - 1800))
            if not active or session.get("email_verified") != digest(recovery_email()):
                end_staff_session()
                return redirect(url_for("login"))
            g.staff_key = key
            g.verified_until = active["verified_until"] or 0
            background = request.method == "GET" and (
                request.headers.get("X-Saffron-Poll") == "1" or request.headers.get("Sec-Fetch-Dest") in ("empty", "image"))
            if not background and now - active["last_seen"] >= 60:
                db().execute("UPDATE staff_sessions SET last_seen=? WHERE digest=?", (now, key))
            if session.get("upgrade_password") and request.endpoint not in ("change_password", "logout"):
                return redirect(url_for("change_password"))
            if demo_id or request.endpoint == "start_demo":
                if shared:
                    return load_practice(key, demo_id, now)
                close_db(None)
                demo_lock.acquire()
                g.demo_locked = True
                for owner, (_, connection, expiry) in list(demos.items()):
                    if expiry <= now or (owner == key and not demo_id):
                        demos.pop(owner)
                        connection.close()
                if not demo_id:
                    if len(demos) >= 8:
                        abort(503, "All demo spaces are busy. Try again later.")
                    demo_id = secrets.token_urlsafe(16)
                    connection = new_practice()
                elif key not in demos or demos[key][0] != demo_id:
                    flash("Demo expired. Start a new demo from Floor overview.")
                    return redirect(url_for("floor"))
                else:
                    connection = demos[key][1]
                demos[key] = (demo_id, connection, now + 1800)
                g.demo = demo_id
                g.practice_db = connection

    def new_practice():
        connection = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript(SCHEMA)
        connection.execute("""CREATE TABLE phone_invite(
            table_id INTEGER PRIMARY KEY REFERENCES tables(id), token TEXT NOT NULL UNIQUE,
            expires INTEGER NOT NULL, link TEXT NOT NULL, svg TEXT NOT NULL,
            claimed INTEGER NOT NULL DEFAULT 0)""")
        connection.executemany("INSERT INTO tables VALUES(?,?)",
                               [(i, secrets.token_urlsafe(12)) for i in range(1, 7)])
        return connection

    def load_practice(owner, demo_id, now):
        # Lock only the selected demo until its request commits. Each worker
        # restores an isolated SQLite image, never a live restaurant connection.
        conn = db()
        conn.execute("BEGIN")
        g.practice_tx = conn
        conn.execute("SET LOCAL lock_timeout = '5s'")
        if not demo_id:
            conn.execute("SELECT pg_advisory_xact_lock(713593)")
            conn.execute("DELETE FROM practice_sessions WHERE expires<=? OR owner_key=?", (now, owner))
            if one("SELECT count(*) AS n FROM practice_sessions")["n"] >= 8:
                abort(503, "All demo spaces are busy. Try again later.")
            demo_id = secrets.token_urlsafe(16)
            g.practice_db = new_practice()
            conn.execute("INSERT INTO practice_sessions VALUES(?,?,?,?)",
                         (owner, demo_id, now + 1800, g.practice_db.serialize()))
        else:
            row = one("""SELECT p.* FROM practice_sessions p JOIN staff_sessions s
                         ON p.owner_key=s.digest WHERE p.demo_id=? AND p.expires>?
                         AND s.expires>? AND s.last_seen>? FOR UPDATE OF p""",
                      (demo_id, now, now, now - 1800))
            if not row or (owner and owner != row["owner_key"]):
                if not owner:
                    abort(410, "This demo ended. Ask staff for a new QR code.")
                flash("Demo expired. Start a new demo from Floor overview.")
                return redirect(url_for("floor"))
            g.practice_db = sqlite3.connect(":memory:", isolation_level=None)
            g.practice_db.deserialize(bytes(row["payload"]))
            g.practice_db.row_factory = sqlite3.Row
            g.practice_db.execute("PRAGMA foreign_keys=ON")
            if owner:
                conn.execute("UPDATE practice_sessions SET expires=? WHERE demo_id=?", (now + 1800, demo_id))
            else:
                owner = row["owner_key"]
                g.phone = True
        g.practice_owner = owner
        g.demo = demo_id

    @app.after_request
    def finish_practice(response):
        conn = g.get("practice_tx")
        if conn:
            if response.status_code >= 500:
                conn.rollback()
            else:
                if g.get("demo") and g.practice_db.total_changes:
                    conn.execute("UPDATE practice_sessions SET payload=? WHERE demo_id=?",
                                 (g.practice_db.serialize(), g.demo))
                conn.commit()
            g.pop("practice_tx")
        return response

    @app.url_defaults
    def demo_urls(endpoint, values):
        if endpoint in demo_views and g.get("demo"):
            values["demo_id"] = g.demo

    @app.post("/ops/demo")
    def start_demo():
        if request.form.get("mode") == "multi":
            with write() as conn:
                for table in all_rows("SELECT id FROM tables"):
                    issue_phone_invite(conn, table["id"])
            return redirect(url_for("floor"))
        if request.form.get("mode") == "phone":
            return pair_phone(1)
        return staff_action("table-code", 1)

    def open_phone_demo(demo_id):
        # Never give the phone the owner's session or extend the owner's timeout.
        if shared:
            load_practice(None, demo_id, int(time()))
            return validate_phone()
        with demo_lock:
            owner = next((key for key, entry in demos.items() if entry[0] == demo_id), None)
        now = int(time())
        if not owner or not one("""SELECT 1 FROM staff_sessions
                WHERE digest=? AND expires>? AND last_seen>?""", (owner, now, now - 1800)):
            abort(410, "This demo ended. Ask staff for a new QR code.")
        close_db(None)
        demo_lock.acquire()
        g.demo_locked = True
        entry = demos.get(owner)
        if not entry or entry[0] != demo_id or entry[2] <= time():
            abort(410, "This demo ended. Ask staff for a new QR code.")
        g.demo, g.practice_db, g.phone = demo_id, entry[1], True
        g.practice_owner = owner
        return validate_phone()

    def validate_phone():
        if request.endpoint != "join_phone":
            table = table_by_token(request.view_args["token"])
            if not admitted_visit(table):
                abort(410, "Table access ended. Scan a new demo QR code.")
            if request.endpoint == "guest_action" and request.view_args["action"] == "check-in":
                abort(403)

    def issue_phone_invite(conn, table_id):
        token = secrets.token_urlsafe(16)
        origin = guest_origin() or request.host_url.rstrip("/")
        link = origin + url_for("join_phone", invitation=token)
        # Keep QR images in the private demo so floor refreshes don't make six
        # extra authenticated requests. Only the QR encoder supplies SVG markup.
        svg = qr_svg(link)
        conn.execute("""INSERT INTO phone_invite(table_id,token,expires,link,svg) VALUES(?,?,?,?,?)
                        ON CONFLICT(table_id) DO UPDATE SET token=excluded.token,claimed=0,
                        expires=excluded.expires,link=excluded.link,svg=excluded.svg""",
                     (table_id, token, int(time()) + 300, link, svg))

    @app.post("/demo/<demo_id>/pair/<int:identifier>")
    def pair_phone(identifier):
        with write() as conn:
            if not one("SELECT id FROM tables WHERE id=?", (identifier,)):
                abort(404)
            issue_phone_invite(conn, identifier)
        return redirect(url_for("floor", _anchor=f"pair-{identifier}"))

    @app.route("/demo/<demo_id>/join/<invitation>", methods=["GET", "POST"])
    def join_phone(invitation):
        invite = one("""SELECT t.id,t.token FROM phone_invite i JOIN tables t ON t.id=i.table_id
                        WHERE i.token=? AND i.expires>? AND i.claimed=0""", (invitation, int(time())))
        if not invite:
            abort(410, "This link has expired or was already used. Ask staff for a new demo QR code.")
        if request.method == "GET":
            return render_template("join_phone.html", table=invite["id"])
        if session.get("staff_token") and digest(session["staff_token"]) == g.practice_owner:
            abort(400, "Open this link on a separate phone or browser.")
        with write() as conn:
            # Keep the rotation deadline, but retire the secret and QR immediately.
            if not conn.execute("""UPDATE phone_invite SET claimed=1,token=?,link='',svg=''
                                   WHERE token=? AND expires>? AND claimed=0""",
                                (secrets.token_urlsafe(16), invitation, int(time()))).rowcount:
                abort(410, "Ask staff for a new demo QR code.")
            visit = visit_for(invite, create=True)
            conn.execute("""INSERT INTO table_devices(device,visit_id,expires) VALUES(?,?,?)
                            ON CONFLICT(device) DO UPDATE SET visit_id=excluded.visit_id, expires=excluded.expires""",
                         (digest(member_id()), visit["id"], int(time()) + 7200))
        session["paired_demo"] = g.demo
        return redirect(url_for("guest", token=invite["token"]))

    def exit_demo():
        if shared:
            g.practice_tx.execute("DELETE FROM practice_sessions WHERE demo_id=?", (g.demo,))
        else:
            demos.pop(digest(session["staff_token"]))[1].close()
        g.pop("demo")
        flash("Demo ended. Test data cleared.")
        return redirect(url_for("floor"))

    app.add_url_rule("/demo/<demo_id>/exit", view_func=exit_demo, methods=["POST"])

    @app.after_request
    def headers(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        elif request.path.endswith(".webp") and response.status_code in (200, 304):
            response.headers["Cache-Control"] = "public, max-age=86400"
        # Keep table and invitation paths private while allowing browsers to
        # send a non-null Origin on same-origin form submissions.
        response.headers["Referrer-Policy"] = "strict-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        if request.path.startswith(("/demo/", "/ops/", "/t/")):
            response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        geo = "(self)" if not g.get("demo") and request.endpoint in ("guest", "location_settings") else "()"
        response.headers["Permissions-Policy"] = f"camera=(), microphone=(), geolocation={geo}"
        if app.config["SESSION_COOKIE_SECURE"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        response.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; "
            "object-src 'none'; frame-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        return response

    @app.context_processor
    def globals_for_templates():
        return dict(csrf_token=csrf_token, stations=STATIONS, methods=METHODS, reasons=REASONS, now=int(time()),
                    demo=g.get("demo"), phone=g.get("phone"), prefix="/demo/" + g.demo if g.get("demo") else "")

    @app.template_filter("money")
    def money(value):
        return f"₹{value:,.0f}"

    def integer(value, low, high):
        try:
            number = int(value)
        except (TypeError, ValueError, OverflowError):
            abort(400, "Enter a valid number.")
        if not low <= number <= high:
            abort(400, "Number is outside the supported range.")
        return number

    def member_id():
        if "member" not in session:
            session["member"] = secrets.token_urlsafe(18)
        return session["member"]

    def ensure_member(conn, member):
        conn.execute("INSERT INTO members(id) VALUES(?) ON CONFLICT DO NOTHING", (member,))

    def record_guest(conn, visit_id, member, stamp):
        # Contact details are voluntary and never used as proof of identity.
        name = " ".join(request.form.get("guest_name", "").split())
        mobile = request.form.get("mobile", "").strip().translate(str.maketrans("", "", " -()"))
        digits = mobile.removeprefix("+")
        if len(name) > 60 or not all(c.isprintable() for c in name):
            abort(400, "Use a name of up to 60 characters.")
        if mobile and not (digits.isascii() and digits.isdigit() and 7 <= len(digits) <= 15):
            abort(400, "Enter 7 to 15 mobile digits with an optional country code, or leave it blank.")
        conn.execute("""INSERT INTO guest_records(visit_id,member_id,guest_name,mobile,created)
                        VALUES(?,?,?,?,?) ON CONFLICT(visit_id,member_id) DO UPDATE SET
                        guest_name=COALESCE(NULLIF(excluded.guest_name,''),guest_records.guest_name),
                        mobile=COALESCE(NULLIF(excluded.mobile,''),guest_records.mobile)""",
                     (visit_id, member, name, mobile, stamp))

    def table_by_token(token):
        table = one("SELECT * FROM tables WHERE token=?", (token,))
        if table is None:
            abort(404)
        return table

    def seating_key(table):
        previous = one("SELECT MAX(id) AS last FROM visits WHERE table_id=? AND closed IS NOT NULL", (table["id"],))
        return f"seating-{previous['last'] or 0}"

    def visit_for(table, create=False):
        visit = one("SELECT * FROM visits WHERE table_id=? AND closed IS NULL", (table["id"],))
        if visit is None and create:
            db().execute("INSERT INTO visits(table_id,opened) VALUES(?,?)", (table["id"], int(time())))
            visit = visit_for(table)
        return visit

    def admitted_visit(table):
        # Tie access to the signed browser session and the current open visit.
        return one("""SELECT v.* FROM visits v JOIN table_devices d ON d.visit_id=v.id
                      WHERE v.table_id=? AND v.closed IS NULL AND d.device=? AND d.expires>?""",
                   (table["id"], digest(member_id()), int(time())))

    def dining_zone():
        row = one("SELECT value FROM settings WHERE key='dining_zone'")
        return parse_zone(row["value"] if row else None)

    def parse_zone(value):
        if not value:
            return None
        try:
            zone = loads(value)
            if any(type(zone[key]) not in (int, float) for key in ("latitude", "longitude", "radius")):
                return None
            coordinates(zone)
            if type(zone["radius"]) is int and 10 <= zone["radius"] <= 100:
                return zone
        except (ValueError, KeyError, TypeError, OverflowError):
            pass
        return None

    def require_location():
        if g.get("demo") and db() is g.practice_db:
            return
        zone = dining_zone()
        if not zone:
            abort(403, "Ordering paused. Staff must confirm the restaurant location first.")
        if not location_matches(zone, request.form, time()):
            abort(403, "Location could not be verified. Return to the restaurant menu, allow precise location and retry at your table.")

    @app.route("/ops/location", methods=["GET", "POST"])
    def location_settings():
        def failed(reason):
            app.logger.warning("Location save failed: %s", reason)
            return render_template("ops.html", tab="location", zone=dining_zone(),
                                   save_error=reason), 422

        if request.method == "POST":
            if os.getenv("RENDER") and not postgres_url:
                return failed("Connect a persistent PostgreSQL database on Render before saving.")
            try:
                lat, lon = coordinates({k: request.form[k].strip().replace(",", ".")
                                        for k in ("latitude", "longitude")})
                radius = int(request.form["radius"])
                if not 10 <= radius <= 100:
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                return failed("Enter valid coordinates and a radius of 10 to 100 metres.")
            record = check_staff_password()
            if not record:
                return failed("The staff password did not match. Check it and retry.")
            with write() as conn:
                if not one("SELECT 1 FROM settings WHERE key='password' AND value=?", (record["value"],)):
                    abort(403)
                revision = secrets.token_hex(12)
                zone = dumps(dict(latitude=lat, longitude=lon, radius=radius, revision=revision,
                                  saved_at=datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")))
                conn.execute("""INSERT INTO settings(key,value) VALUES('dining_zone',?)
                                ON CONFLICT(key) DO UPDATE SET value=excluded.value""", (zone,))
                conn.execute("DELETE FROM table_codes")
                conn.execute("DELETE FROM table_devices")
            # Confirm the committed revision on a separate request and connection.
            return redirect(url_for("location_settings", saved=revision))
        zone = dining_zone()
        if request.args.get("saved"):
            if not zone or zone.get("revision") != request.args["saved"]:
                return failed("The saved version could not be confirmed. Check the current pin.")
            flash("Location saved and verified. Give seated guests fresh table codes.")
        simulation = None
        if request.args.get("test") == "1":
            now = time()
            sample = dict(latitude=10, longitude=20, radius=40)
            point = dict(latitude=10, longitude=20, accuracy=5, located_at=now*1000)
            simulation = [("At the centre", location_matches(sample, point, now)),
                          ("110 m away", location_matches(sample, dict(point, latitude=10.001), now)),
                          ("Location unavailable", location_matches(sample, {}, now))]
        return render_template("ops.html", tab="location", zone=zone, simulation=simulation)

    def check_in(table):
        code = request.form.get("code", "").strip()
        with write() as conn:
            require_location()
            now = int(time())
            entry = one("""SELECT c.* FROM table_codes c JOIN visits v ON v.id=c.visit_id
                           WHERE v.table_id=? AND v.closed IS NULL AND c.expires>? AND c.failures<8""",
                        (table["id"], now))
            if entry and code.isascii() and secrets.compare_digest(entry["code"], code):
                conn.execute("DELETE FROM table_codes WHERE visit_id=?", (entry["visit_id"],))
                conn.execute("""INSERT INTO table_devices(device, visit_id, expires) VALUES(?,?,?)
                                ON CONFLICT(device) DO UPDATE SET visit_id=excluded.visit_id, expires=excluded.expires""",
                             (digest(member_id()), entry["visit_id"], now + 7200))
                flash("Table verified. You can now order on this device.")
            else:
                if entry and len(code) == 8 and code.isascii() and code.isdigit():
                    conn.execute("UPDATE table_codes SET failures=failures+1 WHERE visit_id=?", (entry["visit_id"],))
                flash("Code unavailable or incorrect. Ask your server for a fresh table code.")
        return redirect(url_for("guest", token=table["token"]))

    def attach_details(orders, kitchen=False):
        # Batch by order ID to keep query size bounded, including on SQLite.
        for start in range(0, len(orders), 400):
            group = {o["id"]: o for o in orders[start:start+400]}
            ids = tuple(group)
            placeholders = ",".join("?" for _ in ids)
            for order in group.values():
                order.update(items=[], tickets={}, total=0)
            for item in all_rows(f"SELECT * FROM items WHERE order_id IN ({placeholders}) ORDER BY order_id,id", ids):
                order = group[item["order_id"]]
                order["items"].append(item)
                order["total"] += item["unit"] * item["qty"]
            if kitchen:
                for ticket in all_rows(f"SELECT * FROM tickets WHERE order_id IN ({placeholders})", ids):
                    group[ticket["order_id"]]["tickets"][ticket["station"]] = ticket

    def orders_for(visit_id):
        orders = [dict(row) for row in all_rows("""SELECT o.*, COALESCE(om.redeemed,0) AS redeemed
            FROM orders o LEFT JOIN order_members om ON om.order_id=o.id
            WHERE o.visit_id=? ORDER BY o.id DESC""", (visit_id,))]
        attach_details(orders)
        return orders

    @app.get("/")
    def home():
        return render_template("welcome.html")

    @app.get("/m/<int:table_id>")
    @app.get("/customers")
    def customers(table_id=None):
        from_card = table_id is not None
        if not from_card:
            table_id = request.args.get("table", type=int)
        if table_id is not None:
            table = one("SELECT token FROM tables WHERE id=?", (table_id,))
            if table:
                return redirect(url_for("guest", token=table["token"]))
            if from_card:
                abort(404)
            flash("Choose one of the listed tables.")
        return render_template("customers.html", tables=all_rows("SELECT id FROM tables ORDER BY id"))

    def check_staff_password():
        # Reserve an attempt before hashing. All workers share one staff account.
        now = int(time())
        nonce = secrets.token_hex(16)
        with write() as conn:
            conn.execute("DELETE FROM staff_attempts WHERE stamp<=?", (now - 900,))
            stamps = [r["stamp"] for r in all_rows("SELECT stamp FROM staff_attempts ORDER BY stamp")]
            wait = max([0] + [stamps[-limit] + window - now for limit, window in ((6, 60), (20, 900))
                              if len(stamps) >= limit])
            if wait:
                abort(Response(f"Too many sign-in attempts. Try again in {wait} seconds.", 429,
                               headers={"Retry-After": str(wait)}, mimetype="text/plain"))
            conn.execute("INSERT INTO staff_attempts VALUES(?,?)", (nonce, now))
            record = one("SELECT value FROM settings WHERE key='password'")
        password = request.form.get("current_password" if request.endpoint in ("change_password", "location_settings") else "password", "")
        with hash_slots:
            valid = record and check_password_hash(record["value"], password)
        if valid:
            db().execute("DELETE FROM staff_attempts WHERE nonce=?", (nonce,))
            return record
        return None

    browser_cookie = "staff_browser"
    browser_lifetime = 24 * 60 * 60
    cookie_options = dict(path="/ops", secure=app.config["SESSION_COOKIE_SECURE"],
                          httponly=True, samesite="Lax")

    def browser_key():
        return digest(request.cookies.get(browser_cookie, ""))

    def known_browser():
        if not request.cookies.get(browser_cookie) or not recovery_email():
            return None
        return one("""SELECT expires FROM staff_browsers
                      WHERE digest=? AND recipient_hash=? AND expires>?""",
                   (browser_key(), digest(recovery_email()), int(time())))

    @app.route("/ops/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            if request.form.get("action") == "forget":
                db().execute("DELETE FROM staff_browsers WHERE digest=?", (browser_key(),))
                response = redirect(url_for("login"))
                response.delete_cookie(browser_cookie, **cookie_options)
                return response
            record = check_staff_password()
            if record:
                if request.cookies.get(browser_cookie) and strong_password(request.form["password"]):
                    with write() as conn:
                        trusted = known_browser()
                        if trusted and one("SELECT 1 FROM settings WHERE key='password' AND value=?",
                                           (record["value"],)):
                            # A password-only login never extends the original email check.
                            start_staff_session(conn, deadline=trusted["expires"])
                            session["browser_reference"] = browser_key()
                            return redirect(url_for("floor"))
                return issue_login_code(record)
            flash("That password did not match.")
        return render_template("login.html", trusted=known_browser())

    def verifier(challenge, code):
        return hmac.new(app.secret_key.encode(), f"staff-otp:{challenge}:{code}".encode(), sha256).hexdigest()

    def pending_code(now):
        key = digest(session.get("pending_login", ""))
        return one("""SELECT * FROM staff_login_codes WHERE challenge=? AND issued>?
                      AND attempts<5 AND verifier<>'' AND recipient_hash=?""",
                   (key, now - 300, digest(recovery_email())))

    def issue_login_code(record=None):
        address = recovery_email()
        if not address or (not test_mail and not os.getenv("RESEND_API_KEY")):
            return render_template("login.html", error="Staff email is not configured. Contact the owner."), 503
        challenge = secrets.token_urlsafe(32)
        with write() as conn:
            now = int(time())
            previous = pending_code(now)
            if previous and now - previous["issued"] < 60:
                flash("Wait one minute between code requests.")
                return redirect(url_for("verify_login"))
            if record is None:
                if not previous:
                    return redirect(url_for("login"))
                upgrade = previous["upgrade"]
            else:
                if not one("SELECT 1 FROM settings WHERE key='password' AND value=?", (record["value"],)):
                    return redirect(url_for("login"))
                upgrade = int(not strong_password(request.form["password"]))
            # Retain consumed reservations for the shared email delivery limit.
            conn.execute("DELETE FROM staff_login_codes WHERE issued<=?", (now - 900,))
            if one("SELECT COUNT(*) AS n FROM staff_login_codes")["n"] >= 8:
                flash("Email limit reached. Try again later.")
                return redirect(url_for("verify_login" if previous else "login"))
            if previous:
                conn.execute("UPDATE staff_login_codes SET verifier='' WHERE challenge=?", (previous["challenge"],))
            code = f"{secrets.randbelow(1000000):06d}"
            conn.execute("INSERT INTO staff_login_codes VALUES(?,?,?,?,?,?)",
                         (digest(challenge), verifier(challenge, code), now, 0, upgrade, digest(address)))
        # Do not hold a database write lock during the network request.
        close_db(None)
        session.pop("pending_login", None)
        try:
            if test_mail:
                # Private test inbox accessible only to the Neon owner.
                db().execute("INSERT INTO preview_inbox.messages(code) VALUES (?)", (code,))
            else:
                send_staff_code(address, code)
        except (OSError, ValueError, AttributeError):
            app.logger.error("Staff sign-in email delivery failed.")
            db().execute("UPDATE staff_login_codes SET verifier='' WHERE challenge=?", (digest(challenge),))
            return render_template("login.html", error="Could not send the sign-in code. Try again later."), 503
        session.update(pending_login=challenge, csrf=secrets.token_urlsafe(24))
        return redirect(url_for("verify_login"))

    @app.route("/ops/verify", methods=["GET", "POST"])
    def verify_login():
        if not session.get("pending_login"):
            return redirect(url_for("login"))
        if request.method == "GET":
            if pending_code(int(time())):
                return render_template("login.html", verify=True)
        elif request.form.get("action") == "resend":
            return issue_login_code()
        else:
            code = request.form.get("code", "").strip()
            with write() as conn:
                row = pending_code(int(time()))
                if row:
                    valid = (len(code) == 6 and code.isascii() and code.isdigit() and
                             secrets.compare_digest(row["verifier"], verifier(session["pending_login"], code)))
                    if valid:
                        conn.execute("UPDATE staff_login_codes SET verifier='' WHERE challenge=?", (row["challenge"],))
                        start_staff_session(conn, bool(row["upgrade"]))
                        if row["upgrade"]:
                            flash("Choose a stronger staff password before opening the workspace.")
                            return redirect(url_for("change_password"))
                        response = redirect(url_for("floor"))
                        now = int(time())
                        conn.execute("DELETE FROM staff_browsers WHERE expires<=? OR digest=?",
                                     (now, browser_key()))
                        if request.form.get("shared") != "yes":
                            token = secrets.token_urlsafe(32)
                            conn.execute("INSERT INTO staff_browsers VALUES(?,?,?)",
                                         (digest(token), row["recipient_hash"], now + browser_lifetime))
                            response.set_cookie(browser_cookie, token, max_age=browser_lifetime, **cookie_options)
                            session["browser_reference"] = digest(token)
                        else:
                            response.delete_cookie(browser_cookie, **cookie_options)
                        return response
                    conn.execute("UPDATE staff_login_codes SET attempts=attempts+1 WHERE challenge=?", (row["challenge"],))
                    if row["attempts"] < 4:
                        flash("Incorrect code. Check the latest sign-in email.")
                        return redirect(url_for("verify_login"))
        session.pop("pending_login", None)
        flash("Code expired or unavailable. Sign in again.")
        return redirect(url_for("login"))

    def invalidate_staff_access(conn):
        conn.execute("DELETE FROM staff_browsers")
        conn.execute("DELETE FROM staff_sessions")
        conn.execute("DELETE FROM staff_login_codes")
        conn.execute("DELETE FROM staff_attempts")
        conn.execute("DELETE FROM staff_resets")

    def recovery_email():
        return os.getenv("STAFF_RECOVERY_EMAIL", "").strip().lower()

    def digest(value):
        return sha256(value.encode()).hexdigest()

    @app.route("/ops/forgot-password", methods=["GET", "POST"])
    def forgot_password():
        address = recovery_email()
        key = os.getenv("RESEND_API_KEY")
        origin = os.getenv("RESTAURANT_PUBLIC_URL", "").rstrip("/")
        enabled = bool(address and key and origin.startswith("https://"))
        if request.method == "POST" and enabled:
            if request.form.get("email", "").strip().lower() == address:
                token = secrets.token_urlsafe(32)
                now = int(time())
                with write() as conn:
                    conn.execute("DELETE FROM staff_resets WHERE requested <= ?", (now - 900,))
                    recent = one("SELECT COUNT(*) AS n, MAX(requested) AS last FROM staff_resets")
                    if recent["n"] >= 3 or (recent["last"] and recent["last"] > now - 60):
                        return redirect(url_for("forgot_password", sent=1))
                    conn.execute("INSERT INTO staff_resets VALUES(?,?,?)", (digest(token), now, digest(address)))
                close_db(None)
                link = origin + url_for("reset_staff_password") + "#" + token
                payload = {
                    "from": os.getenv("STAFF_MAIL_FROM", "Saffron House <onboarding@resend.dev>"),
                    "to": [address],
                    "subject": "Reset your Saffron House staff password",
                    "text": f"Use this link within 15 minutes to reset the shared staff password.\n\n{link}\n\nIf you didn't request this, ignore this email."
                }
                message = Request("https://api.resend.com/emails", data=dumps(payload).encode(),
                                  headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                           "User-Agent": "SaffronHouse/1.0"})
                try:
                    with urlopen(message, timeout=12) as response:
                        response.read()
                except OSError:
                    app.logger.error("Staff recovery email delivery failed.")
                    with write() as conn:
                        conn.execute("DELETE FROM staff_resets WHERE digest=?", (digest(token),))
                    # Do not reveal whether the submitted address matched.
            return redirect(url_for("forgot_password", sent=1))
        return render_template("recovery.html", enabled=enabled, sent=request.args.get("sent") == "1")

    @app.route("/ops/reset-password", methods=["GET", "POST"])
    def reset_staff_password():
        if request.method == "POST":
            password = request.form.get("new_password", "")
            token = request.form.get("token", "")
            if not strong_password(password) or password != request.form.get("confirm_password"):
                flash("Enter the same unique passphrase twice, using 15–256 characters. Avoid common sequences.")
                return render_template("recovery.html", reset=True, token=token)
            with write() as conn:
                reset = one("""SELECT digest FROM staff_resets WHERE digest=? AND requested>?
                               AND recipient_hash=?""", (digest(token), int(time()) - 900, digest(recovery_email())))
                if not reset:
                    flash("That link is invalid or expired. Request a new link.")
                    return redirect(url_for("forgot_password"))
                conn.execute("UPDATE settings SET value=? WHERE key='password'", (generate_password_hash(password),))
                invalidate_staff_access(conn)
            session.clear()
            flash("Password reset. Sign in with your new staff password.")
            return redirect(url_for("login"))
        return render_template("recovery.html", reset=True)

    @app.route("/ops/password", methods=["GET", "POST"])
    def change_password():
        if request.method == "POST":
            current = request.form.get("current_password", "")
            new = request.form.get("new_password", "")
            record = check_staff_password()
            if not record:
                flash("The current password is incorrect.")
            elif not strong_password(new):
                flash("Use a unique passphrase of 15–256 characters. Avoid common sequences.")
            elif new != request.form.get("confirm_password"):
                flash("The new passwords do not match.")
            elif new == current:
                flash("Choose a different password from the current one.")
            else:
                password_hash = generate_password_hash(new)
                with write() as conn:
                    updated = conn.execute("UPDATE settings SET value=? WHERE key='password' AND value=?",
                                           (password_hash, record["value"]))
                    if not updated.rowcount:
                        flash("The password changed during this update. Sign in again.")
                        return redirect(url_for("login"))
                    invalidate_staff_access(conn)
                    start_staff_session(conn)
                flash("Staff password changed. Other staff devices must sign in again.")
                return redirect(url_for("floor"))
        stamp = int(time())
        others = one("""SELECT COUNT(*) AS n FROM staff_sessions
                        WHERE digest<>? AND expires>? AND last_seen>?""",
                     (g.staff_key, stamp, stamp - 1800))["n"]
        return render_template("ops.html", tab="password", other_sessions=others)

    @app.post("/ops/sign-out-others")
    def sign_out_others():
        record = check_staff_password()
        if not record:
            flash("The staff password did not match. Sessions unchanged.")
            return redirect(url_for("change_password"))
        with write() as conn:
            if not one("SELECT 1 FROM settings WHERE key='password' AND value=?", (record["value"],)):
                abort(403)
            conn.execute("DELETE FROM staff_browsers WHERE digest<>?", (browser_key(),))
            conn.execute("DELETE FROM staff_sessions WHERE digest<>?", (g.staff_key,))
            conn.execute("DELETE FROM staff_login_codes")
            conn.execute("DELETE FROM staff_resets")
        flash("Other staff sessions ended and outstanding password reset links cancelled.")
        return redirect(url_for("change_password"))

    @app.post("/ops/logout")
    def logout():
        end_staff_session()
        identity = member_id()
        session.clear()
        session["member"] = identity
        return redirect(url_for("login"))

    def credit_win(conn, visit_id, member, game, score):
        if score < WIN_SCORE:
            return 0
        granted = conn.execute("""INSERT INTO game_rewards(visit_id,member_id,game,bonus)
            VALUES(?,?,?,?) ON CONFLICT DO NOTHING""", (visit_id, member, game, GAME_BONUS))
        if granted.rowcount != 1:
            return 0
        conn.execute("UPDATE members SET balance=balance+? WHERE id=?", (GAME_BONUS, member))
        return GAME_BONUS

    def reward_code(member):
        return sha256(("saffron-rewards:" + member).encode()).hexdigest()[:10].upper()

    def wallet(table, member):
        rows = all_rows("""SELECT m.balance, r.game, r.bonus FROM members m
            LEFT JOIN visits v ON v.table_id=? AND v.closed IS NULL
            LEFT JOIN game_rewards r ON r.visit_id=v.id AND r.member_id=m.id
            WHERE m.id=?""", (table["id"], member))
        return dict(balance=rows[0]["balance"] if rows else 0,
                    wins={r["game"]:r["bonus"] for r in rows if r["game"]})

    def standings(table, member):
        rows = all_rows("""
            SELECT v.table_id, s.member_id, s.game, s.points FROM game_bests s
            JOIN visits v ON s.visit_id=v.id WHERE v.closed IS NULL
            UNION ALL
            SELECT v.table_id, q.member_id, 'quiz', SUM(q.correct)*20 FROM quiz_answers q
            JOIN visits v ON q.visit_id=v.id WHERE v.closed IS NULL GROUP BY v.table_id,q.member_id
        """)
        tables, personal = {}, {}
        for row in rows:
            team = tables.setdefault(row["table_id"], {})
            key, points = row["game"], row["points"]
            team[key] = max(team.get(key, 0), points)
            if row["table_id"] == table["id"] and row["member_id"] == member:
                personal[key] = points
        return dict(tables=tables, personal=personal, table=table["id"], **wallet(table, member))

    @app.route("/t/<token>/games/standings", methods=["GET", "POST"])
    def game_standings(token):
        table = table_by_token(token)
        fields = request.args if request.method == "GET" else request.form
        if fields.get("seating") != seating_key(table):
            abort(409)
        if not admitted_visit(table):
            abort(403, "Verify your table before playing.")
        member = member_id()
        if request.method == "GET":
            return standings(table, member)
        game = request.form.get("game", "")
        if game not in GAME_NAMES or game == "quiz":
            abort(400)
        try:
            moves = loads(request.form.get("moves", ""))
        except (ValueError, RecursionError):
            abort(400)
        points = game_points(game, integer(request.form.get("seed"), 0, 2**32-1), moves)
        with write() as conn:
            if request.form.get("seating") != seating_key(table):
                abort(409)
            visit = admitted_visit(table)
            if not visit:
                abort(403, "Verify your table before playing.")
            ensure_member(conn, member)
            conn.execute("""INSERT INTO game_bests(visit_id,member_id,game,points) VALUES(?,?,?,?)
                ON CONFLICT(visit_id,member_id,game) DO UPDATE SET points=excluded.points
                WHERE excluded.points > game_bests.points""", (visit["id"], member, game, points))
            bonus = credit_win(conn, visit["id"], member, game, points)
            return dict(standings(table, member), points=points, bonus=bonus)

    @lru_cache(maxsize=2)
    def menu_cards(can_order):
        # Only public catalog data goes here. Never cache a guest page or session.
        template = app.jinja_env.get_template("menu_cards.html")
        return Markup(template.render(menu_sections=MENU_SECTIONS, can_order=can_order))

    @app.get("/t/<token>")
    def guest(token):
        # Resolve seating, admission and location in one fresh database snapshot.
        state = one("""SELECT t.id, v.id AS visit_id, v.split,
                       (SELECT MAX(id) FROM visits WHERE table_id=t.id AND closed IS NOT NULL) AS previous,
                       (SELECT value FROM settings WHERE key='dining_zone') AS zone
                       FROM tables t
                       LEFT JOIN table_devices d ON d.device=? AND d.expires>?
                       LEFT JOIN visits v ON v.id=d.visit_id AND v.table_id=t.id AND v.closed IS NULL
                       WHERE t.token=?""", (digest(member_id()), int(time()), token))
        if state is None:
            abort(404)
        table = dict(id=state["id"], token=token)
        seating = f"seating-{state['previous'] or 0}"
        visit = dict(id=state["visit_id"], split=state["split"]) if state["visit_id"] else None
        geo_required = not g.get("demo") and parse_zone(state["zone"]) is not None
        tab = request.args.get("view", "menu")
        if not visit or tab not in ("menu", "orders", "service", "bill", "extras"):
            tab = "menu"
        if tab in ("orders", "bill"):
            orders = orders_for(visit["id"])
        else:
            orders = all_rows("SELECT status FROM orders WHERE visit_id=? AND status NOT IN ('Served','Declined')",
                              (visit["id"],)) if visit else []
        bill = [item for order in reversed(orders) if order["status"] != "Declined"
                for item in order["items"]] if tab == "bill" else []
        calls = all_rows("SELECT * FROM calls WHERE visit_id=? ORDER BY id DESC", (visit["id"],)) if visit else []
        payments = all_rows("SELECT * FROM payments WHERE visit_id=? ORDER BY part", (visit["id"],)) if tab == "bill" else []
        review = one("""SELECT stars,note FROM guest_records
                        WHERE visit_id=? AND member_id=? AND stars IS NOT NULL""",
                     (visit["id"], member_id())) if tab == "bill" else None
        total = sum(item["unit"] * item["qty"] for item in bill)
        can_pay = bool(bill) and all(order["status"] in ("Served", "Declined") for order in orders)
        tip = one("SELECT percent FROM tips WHERE visit_id=?", (visit["id"],)) if tab == "bill" else None
        tip = tip["percent"] if tip else 0
        member = member_id()
        rankings = standings(table, member) if tab == "extras" else None
        earned = one("""SELECT SUM(om.awarded) AS points FROM order_members om JOIN orders o ON o.id=om.order_id
                        WHERE om.member_id=? AND o.visit_id=?""", (member, visit["id"]))["points"] if tab == "extras" else 0
        answers = all_rows("SELECT * FROM quiz_answers WHERE visit_id=? AND member_id=? ORDER BY round",
                           (visit["id"], member)) if tab == "extras" else []
        scores = all_rows("""SELECT MIN(nickname) AS nickname,SUM(correct) AS points FROM quiz_answers WHERE visit_id=?
            GROUP BY member_id ORDER BY points DESC,nickname""", (visit["id"],)) if tab == "extras" else []
        question = QUIZ[len(answers)] if len(answers) < len(QUIZ) else None
        demo_code = one("""SELECT code FROM table_codes c JOIN visits v ON v.id=c.visit_id
                           WHERE v.table_id=? AND v.closed IS NULL AND c.expires>? AND c.failures<8""",
                        (table["id"], int(time()))) if g.get("demo") and not visit else None
        # Release the pool slot or demo lock before rendering the response.
        if not g.get("practice_tx"):
            close_db(None)
        can_order = bool((geo_required or g.get("demo")) and visit and not visit["split"])
        return render_template(
            "guest.html", table=table, token=token, seating=seating, dish_photos=DISH_PHOTOS,
            menu_cards=menu_cards(can_order) if tab == "menu" else None,
            geo_required=geo_required, demo_code=demo_code,
            visit=visit, orders=orders, bill=bill,
            calls=calls, payments=payments, review=review, total=total, can_pay=can_pay, tab=tab, eta=ETA,
            request_id=secrets.token_urlsafe(18), deal_price=DEAL_PRICE, tip=tip, tip_choices=TIPS,
            tip_amount=(total * tip + 50) // 100, earned=earned,
            card_quotes={str(n): [card_saving(total, n, i, payments) for i in range(1, n + 1)]
                         for n in (1, 2, 3) if not visit["split"] or n == visit["split"]} if can_pay else {},
            card_cap=CARD_CAP,
            rewards=REWARDS, reward_menu=MENU, game_bonus=GAME_BONUS, win_score=WIN_SCORE,
            balance=rankings["balance"] if rankings else 0,
            answers=answers, question=question, rounds=len(QUIZ), scores=scores, game_names=GAME_NAMES,
            rankings=rankings, reward_code=reward_code(member),
        )

    @app.post("/t/<token>/<action>")
    def guest_action(token, action):
        table = table_by_token(token)
        if action == "check-in":
            return check_in(table)
        tab = {"order": "orders", "call": "service", "pay": "bill", "review": "bill", "quiz": "extras", "redeem": "extras"}.get(action)
        if not tab:
            abort(404)
        with write() as conn:
            visit = admitted_visit(table)
            if visit is None:
                abort(403, "Ordering access is required. Reopen the menu and ask your server for a table code.")
            if action in ("order", "redeem"):
                require_location()
            stamp = int(time())
            visit_id = visit["id"]
            if request.form.get("visit") != str(visit_id) and request.form.get("visit") != seating_key(table):
                abort(409, "This visit has changed. Reload the menu to continue.")
            if action == "order":
                if visit["split"]:
                    abort(409, "This table has started paying. Ask staff before placing another order.")
                request_id = request.form.get("request_id", "")
                if not 16 <= len(request_id) <= 64:
                    abort(400)
                if one("SELECT 1 FROM orders WHERE request_id=?", (request_id,)):
                    return redirect(url_for("guest", token=token, view=tab, submitted=request_id))
                recent = one("SELECT COUNT(*) AS n FROM orders WHERE visit_id=? AND created>?",
                             (visit_id, stamp - 60))
                if recent["n"] >= 15:
                    abort(429, "Several orders just arrived for this table. Wait a minute before ordering again.")
                try:
                    cart = loads(request.form.get("cart", ""))
                except (ValueError, RecursionError):
                    abort(400, "Invalid order.")
                if not isinstance(cart, list) or not 1 <= len(cart) <= 30:
                    abort(400, "Add between 1 and 30 different selections.")
                member = member_id()
                ensure_member(conn, member)
                lines = []
                for line in cart:
                    if not isinstance(line, dict):
                        abort(400)
                    dish = MENU.get(integer(line.get("id"), 1, max(MENU)))
                    qty = integer(line.get("qty"), 1, 20)
                    size, spice, notes = line.get("size"), line.get("spice"), line.get("notes", "")
                    if not dish or size not in (("Half", "Full") if dish[8] else ("Regular",)) or spice not in ("Mild", "Medium", "Hot"):
                        abort(400, "Invalid dish options.")
                    if (not isinstance(notes, str) or len(notes) > 160 or "\x00" in notes
                            or any(0xD800 <= ord(char) <= 0xDFFF for char in notes)):
                        abort(400, "Keep each note under 160 characters.")
                    unit = dish[3] * 3 // 4 if size == "Half" else dish[3]
                    lines.append((dish[0], size, spice, notes.strip(), qty, unit, dish[6]))
                    if line.get("deal") is True:
                        if dish != MENU[1]:
                            abort(400, "This dish does not have a lassi offer.")
                        lines.append(("Mango Lassi (meal deal)", "Regular", "Mild", "", qty, DEAL_PRICE, "Drinks"))
                order_id = conn.execute(
                    "INSERT INTO orders(visit_id,guests,created,request_id) VALUES(?,?,?,?) RETURNING id",
                    (visit_id, integer(request.form.get("guests"), 1, 12), stamp, request_id),
                ).fetchone()["id"]
                conn.executemany("INSERT INTO items(order_id,dish,size,spice,notes,qty,unit,station) VALUES(?,?,?,?,?,?,?,?)",
                                 [(order_id, *line) for line in lines])
                conn.execute("INSERT INTO order_members(order_id,member_id) VALUES(?,?)", (order_id, member))
                record_guest(conn, visit_id, member, stamp)
                flash("Order placed. The team will confirm it shortly.")
            elif action == "call":
                reason = request.form.get("reason")
                if reason not in REASONS:
                    abort(400)
                conn.execute("INSERT INTO calls(visit_id,reason,created) VALUES(?,?,?) ON CONFLICT DO NOTHING", (visit_id, reason, stamp))
                flash("The team has your request.")
            elif action == "pay":
                orders = orders_for(visit_id)
                total = sum(order["total"] for order in orders if order["status"] == "Served")
                if not any(order["status"] == "Served" for order in orders) or any(order["status"] not in ("Served", "Declined") for order in orders):
                    abort(409, "Payment opens once all orders have been served.")
                if not total:
                    abort(409, "No payment is needed for complimentary items.")
                split = integer(request.form.get("split"), 1, 3)
                part = integer(request.form.get("part", 1), 1, split)
                method = request.form.get("method")
                tip = integer(request.form.get("tip", 0), 0, 15)
                saved_tip = one("SELECT percent FROM tips WHERE visit_id=?", (visit_id,))
                if (method not in METHODS or tip not in TIPS or (visit["split"] and split != visit["split"])
                        or (saved_tip and tip != saved_tip["percent"])):
                    abort(409, "The split or payment choice is no longer available.")
                conn.execute("UPDATE visits SET split=? WHERE id=?", (split, visit_id))
                conn.execute("INSERT INTO tips VALUES(?,?) ON CONFLICT DO NOTHING", (visit_id, tip))
                previous = all_rows("SELECT part,method,discount FROM payments WHERE visit_id=?", (visit_id,))
                if any(p["part"] == part for p in previous):
                    flash("This share has already been requested. Check your updated bill.")
                    return redirect(url_for("guest", token=token, view="bill"))
                discount = card_saving(total, split, part, previous) if method == "Card" else 0
                amount = bill_share(total + (total * tip + 50) // 100, split, part) - discount
                if "quoted_amount" in request.form and request.form["quoted_amount"] != str(amount):
                    flash("The amount changed. Check your updated share before requesting payment.")
                    return redirect(url_for("guest", token=token, view="bill"))
                payer = request.form.get("payer", "").strip()
                if len(payer) > 60:
                    abort(400, "Use a payer name of up to 60 characters.")
                conn.execute("INSERT INTO payments(visit_id,part,amount,method,payer,discount) VALUES(?,?,?,?,?,?)",
                             (visit_id, part, amount, method, payer, discount))
                flash("Payment request sent to staff.")
            elif action == "quiz":
                member = member_id()
                ensure_member(conn, member)
                previous = all_rows("SELECT nickname FROM quiz_answers WHERE visit_id=? AND member_id=? ORDER BY round",
                                    (visit_id, member))
                round_number = integer(request.form.get("round"), 0, len(QUIZ) - 1)
                nickname = previous[0]["nickname"] if previous else request.form.get("nickname", "").strip()
                if not 1 <= len(nickname) <= 24:
                    abort(400, "Enter a quiz nickname of up to 24 characters.")
                if round_number == len(previous):
                    answer = integer(request.form.get("answer"), 0, 2)
                    correct = answer == QUIZ[round_number][2]
                    conn.execute("INSERT INTO quiz_answers VALUES(?,?,?,?,?)", (visit_id, member, round_number, nickname, int(correct)))
                    flash("Correct!" if correct else f"The answer was {QUIZ[round_number][1][QUIZ[round_number][2]]}.")
                    if round_number + 1 == len(QUIZ):
                        total_right = one("""SELECT SUM(correct) AS n FROM quiz_answers
                            WHERE visit_id=? AND member_id=?""", (visit_id, member))["n"]
                        if credit_win(conn, visit_id, member, "quiz", total_right * 20):
                            flash(f"Spice Trivia won! +{GAME_BONUS} reward points.")
            elif action == "redeem":
                member = member_id()
                request_id = request.form.get("request_id", "")
                if not 16 <= len(request_id) <= 64:
                    abort(400)
                if one("SELECT 1 FROM orders WHERE request_id=?", (request_id,)):
                    return redirect(url_for("guest", token=token, view="orders"))
                reward_id = integer(request.form.get("reward", "5"), 1, max(MENU))
                if reward_id not in REWARDS:
                    abort(400, "Choose a reward from the list.")
                dish, cost = MENU[reward_id], REWARDS[reward_id]
                if visit["split"] or not conn.execute("UPDATE members SET balance=balance-? WHERE id=? AND balance>=?",
                                                      (cost, member, cost)).rowcount:
                    abort(409, "This reward is unavailable.")
                order_id = conn.execute("INSERT INTO orders(visit_id,guests,created,request_id) VALUES(?,1,?,?) RETURNING id",
                                        (visit_id, stamp, request_id)).fetchone()["id"]
                conn.execute("INSERT INTO items(order_id,dish,size,spice,notes,qty,unit,station) VALUES(?,?,?,?,?,1,0,?)",
                             (order_id, dish[0] + " (reward)", "Regular", dish[5], "", dish[6]))
                conn.execute("INSERT INTO order_members(order_id,member_id,redeemed) VALUES(?,?,?)",
                             (order_id, member, cost))
                record_guest(conn, visit_id, member, stamp)
                flash(f"{dish[0]} requested for {cost} points. Waiting for staff confirmation.")
                tab = "orders"
            else:
                stars = integer(request.form.get("stars"), 1, 5)
                note = request.form.get("note", "").strip()
                if len(note) > 500:
                    abort(400, "Keep reviews under 500 characters.")
                if not one("SELECT 1 FROM orders WHERE visit_id=? AND status='Served'", (visit_id,)):
                    abort(409, "You can review your meal after it is served.")
                member = member_id()
                ensure_member(conn, member)
                if one("SELECT 1 FROM guest_records WHERE visit_id=? AND member_id=? AND stars IS NOT NULL",
                       (visit_id, member)):
                    return redirect(url_for("guest", token=token, view="bill"))
                record_guest(conn, visit_id, member, stamp)
                conn.execute("""UPDATE guest_records SET stars=?,note=?,reviewed=?
                                WHERE visit_id=? AND member_id=?""", (stars, note, stamp, visit_id, member))
                flash("Thank you for your feedback.")
        return redirect(url_for("guest", token=token, view=tab, submitted=request_id if action == "order" else None))

    def guest_wifi():
        saved = one("SELECT value FROM settings WHERE key='guest_wifi'")
        if saved:
            return loads(saved["value"])
        name = os.environ.get("RESTAURANT_WIFI_NAME")
        password = os.environ.get("RESTAURANT_WIFI_PASSWORD")
        if name and password is not None:
            return {"name": name, "password": password}
        return None

    @app.post("/ops/tables/wifi")
    def save_guest_wifi():
        name = request.form.get("name", "")
        password = request.form.get("password", "")
        if request.form.get("security") == "open":
            password = ""
        elif not password:
            flash("Enter the guest Wi-Fi password or choose Open network.")
            return redirect("/ops/tables#guest-wifi")
        if not name.strip() or len(name.encode("utf-8")) > 32 or len(password.encode("utf-8")) > 64:
            flash("Use a network name of up to 32 bytes and a password of up to 64 bytes.")
            return redirect("/ops/tables#guest-wifi")
        with write() as conn:
            conn.execute("INSERT INTO settings VALUES('guest_wifi',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (dumps({"name": name, "password": password}),))
        flash("Guest Wi-Fi saved. Print fresh table cards.")
        return redirect("/ops/tables")

    @app.get("/ops/tables/wifi.svg")
    def guest_wifi_qr():
        network = guest_wifi()
        if not network:
            abort(404)
        return Response(wifi_svg(network["name"], network["password"]), mimetype="image/svg+xml")

    def guest_origin():
        configured = os.environ.get("RESTAURANT_PUBLIC_URL")
        if configured:
            return configured.rstrip("/")
        address = restaurant_ipv4(int(monotonic() // 60))
        if address:
            port = request.environ["SERVER_PORT"]
            return f"{request.scheme}://{address}:{port}"
        return None

    @app.get("/ops/tables/<int:identifier>.svg")
    def table_qr(identifier):
        table = one("SELECT token FROM tables WHERE id=?", (identifier,))
        if table is None:
            abort(404)
        origin = guest_origin()
        if not origin:
            abort(503, "Connect the restaurant computer to Wi-Fi to generate table cards.")
        try:
            return Response(qr_svg(origin + url_for("guest", token=table["token"])), mimetype="image/svg+xml", headers={"Cache-Control": "no-store"})
        except ValueError as error:
            abort(400, str(error))

    @app.get("/ops/rewards")
    def reward_desk():
        scope = request.args.get("scope", "all")
        if scope not in ("all", "open", "closed"):
            abort(400)
        table_id = integer(request.args.get("table", 0), 0, 99999)
        search = request.args.get("q", "").strip()[:40]
        page = integer(request.args.get("page", 1), 1, 1000000)
        # Keep each food award and redemption on one row, even for multi-item orders.
        rows = all_rows("""
            WITH activity AS (
                SELECT o.visit_id, om.member_id, om.awarded, om.redeemed, o.id AS order_id,
                       o.created, o.status, NULL AS game, 0 AS bonus
                FROM order_members om JOIN orders o ON o.id=om.order_id
                UNION ALL
                SELECT visit_id,member_id,0,0,NULL,NULL,NULL,game,bonus FROM game_rewards
                UNION ALL
                SELECT visit_id,member_id,0,0,NULL,NULL,NULL,NULL,0 FROM game_bests
                UNION ALL
                SELECT visit_id,member_id,0,0,NULL,NULL,NULL,NULL,0 FROM quiz_answers WHERE round=0
            )
            SELECT a.*, m.balance, v.table_id, v.closed, q.nickname,
                CASE WHEN a.redeemed>0 THEN
                    (SELECT i.dish FROM items i WHERE i.order_id=a.order_id ORDER BY i.id LIMIT 1)
                END AS dish
            FROM activity a JOIN visits v ON v.id=a.visit_id JOIN members m ON m.id=a.member_id
            LEFT JOIN quiz_answers q ON q.visit_id=v.id AND q.member_id=a.member_id AND q.round=0
            WHERE (?=0 OR v.table_id=?) AND
                (?='all' OR (?='open' AND v.closed IS NULL) OR (?='closed' AND v.closed IS NOT NULL))
            ORDER BY (v.closed IS NULL) DESC, v.id DESC, a.order_id DESC, a.member_id
        """, (table_id, table_id, scope, scope, scope))
        customers = {}
        for row in rows:
            member = row["member_id"]
            if member not in customers:
                customers[member] = dict(code=reward_code(member), names=[], tables=[], balance=row["balance"],
                    food=0, games=0, spent=0, pending=0, wins={}, redemptions=[], active=False)
            guest = customers[member]
            if row["nickname"] and row["nickname"] not in guest["names"]:
                guest["names"].append(row["nickname"])
            if row["table_id"] not in guest["tables"]:
                guest["tables"].append(row["table_id"])
            guest["active"] |= row["closed"] is None
            guest["food"] += row["awarded"]
            guest["games"] += row["bonus"]
            if row["game"]:
                name = GAME_NAMES.get(row["game"], row["game"])
                guest["wins"][name] = guest["wins"].get(name, 0) + row["bonus"]
            if row["redeemed"]:
                status = row["status"]
                if status == "Served":
                    guest["spent"] += row["redeemed"]
                elif status != "Declined":
                    guest["pending"] += row["redeemed"]
                guest["redemptions"].append(dict(order=row["order_id"], table=row["table_id"],
                    actionable=status == "New" and row["closed"] is None,
                    time=datetime.fromtimestamp(row["created"]).strftime("%d %b %Y · %H:%M"),
                    cost=row["redeemed"], status=status, photo=DISH_PHOTOS.get(row["dish"]),
                    name=row["dish"].removesuffix(" (reward)")))
        matches = [g for g in customers.values() if search.casefold() in
                   " ".join([g["code"], *g["names"]]).casefold()]
        matches.sort(key=lambda guest: not any(item["actionable"] for item in guest["redemptions"]))
        count = len(matches)
        pages = max(1, (count+14)//15)
        page = min(page, pages)
        return render_template("ops.html", tab="rewards", guests=matches[(page-1)*15:page*15],
            count=count, page=page, pages=pages, scope=scope, table_id=table_id, search=search,
            tables=all_rows("SELECT id FROM tables ORDER BY id"),
            earned=sum(g["food"]+g["games"] for g in matches),
            served=sum(item["status"]=="Served" for g in matches for item in g["redemptions"]),
            pending=sum(g["pending"]>0 for g in matches))

    customer_rows = """SELECT r.*,v.table_id FROM (
                SELECT visit_id,member_id,guest_name,mobile,stars,note,COALESCE(reviewed,created) AS stamp
                FROM guest_records
                UNION ALL SELECT visit_id,'','','',stars,note,created FROM reviews
            ) r JOIN visits v ON v.id=r.visit_id """
    customer_sort = " ORDER BY stamp DESC,r.visit_id DESC,r.member_id"
    india = timezone(timedelta(hours=5, minutes=30))
    periods = {"all": "All dates", "today": "Today", "week": "This week",
               "month": "This month", "custom": "Custom date range"}

    def customer_dates():
        period = request.form.get("period", "all")
        today = datetime.fromtimestamp(time(), india).replace(hour=0, minute=0, second=0, microsecond=0)
        start = end = today
        if period == "week":
            start = today - timedelta(days=today.weekday())
        elif period == "month":
            start = today.replace(day=1)
        elif period == "custom":
            try:
                start, end = (datetime.strptime(request.form.get(key, ""), "%Y-%m-%d").replace(tzinfo=india)
                              for key in ("start", "end"))
            except ValueError:
                abort(400, "Choose both a start and end date.")
            if start > end or start.year < 1970 or end.year > 9998:
                abort(400, "Choose a valid date range with the end on or after the start.")
        elif period not in periods:
            abort(400, "Choose a date filter.")
        # Compare the same recorded timestamp shown in the directory and workbook.
        bounds = () if period == "all" else (int(start.timestamp()), int((end + timedelta(days=1)).timestamp()))
        return period, start.date(), end.date(), bounds

    def customer_query(bounds):
        if bounds:
            return customer_rows + "WHERE r.stamp >= ? AND r.stamp < ?"
        return customer_rows + "WHERE 1=1"

    @app.route("/ops/customers", methods=["GET", "POST"])
    def customer_desk():
        period, start, end, bounds = customer_dates()
        # POST keeps name and mobile searches out of URLs and access logs.
        term = request.form.get("search", "").strip()[:60]
        page = max(1, min(request.form.get("page", 1, type=int), 1000000))
        size = 25
        query = term.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
        phone = query.translate(str.maketrans("", "", " -()")) or query
        records = all_rows(customer_query(bounds) +
            " AND (LOWER(r.guest_name) LIKE ? ESCAPE '!' OR r.mobile LIKE ? ESCAPE '!')" +
            customer_sort + " LIMIT ? OFFSET ?",
            (*bounds, "%" + query + "%", "%" + phone + "%", size + 1, (page - 1) * size))
        rows = [dict(r, when=datetime.fromtimestamp(r["stamp"], india).strftime("%d %b %Y · %H:%M"))
                for r in records[:size]]
        return render_template("ops.html", tab="customers", records=rows, search=term,
                               periods=periods, period=period, start=start, end=end,
                               page=page, more=len(records) > size)

    def export_rows(bounds):
        sql = customer_query(bounds) + customer_sort
        if postgres_url and not g.get("demo"):
            connection = db().connection
            with connection.transaction(), connection.cursor(name="customer_export") as cursor:
                cursor.execute(sql.replace("?", "%s"), bounds)
                yield from cursor
        else:
            yield from db().execute(sql, bounds)

    @app.post("/ops/customers/export.xlsx")
    def customer_export():
        from xlsxwriter import Workbook

        demo = bool(g.get("demo"))
        label = "Demo-Customers" if demo else "Customers"
        period, start, end, bounds = customer_dates()
        suffix = f"All-{end}" if period == "all" else str(start) if start == end else f"{start}_to_{end}"
        filename = f"Saffron-House-{label}-{suffix}.xlsx"
        output = TemporaryFile()
        try:
            with Workbook(output, {"constant_memory": True, "strings_to_formulas": False,
                                   "strings_to_urls": False}) as book:
                header = book.add_format(dict(bg_color="#49232E", font_color="#FFE1A9",
                                              bold=True, valign="vcenter"))
                styles = []
                for color in ("#FFFFFF", "#F8F3ED"):
                    styles.append([book.add_format(dict(bg_color=color, valign="top",
                        text_wrap=i in (0, 3), num_format=fmt, font_color="#263D32"))
                        for i, fmt in enumerate(("@", "@", "0", "@", "0", "0", "dd mmm yyyy hh:mm"))])
                columns = ["Customer name", "Mobile number", "Food rating / 5", "Food review",
                           "Table", "Visit ID", "Recorded (IST)"]
                sheet = None
                for index, record in enumerate(export_rows(bounds), 1):
                    row = (index - 1) % 1048575 + 1
                    if row == 1:
                        if sheet is not None:
                            sheet.autofilter(0, 0, 1048575, 6)
                        sheet = book.add_worksheet(f"{label} {len(book.worksheets()) + 1}")
                        sheet.freeze_panes(1, 0)
                        sheet.set_row(0, 26)
                        sheet.write_row(0, 0, columns, header)
                        for col, width in enumerate((26, 23, 19, 58, 11, 12, 25)):
                            sheet.set_column(col, col, width)
                    style = styles[row % 2]
                    sheet.set_row(row, min(400, 18 * max(2, len(record["note"]) // 48 + 1,
                                                         record["note"].count("\n") + 1)))
                    for col, field in enumerate(("guest_name", "mobile", "stars", "note", "table_id", "visit_id")):
                        value = record[field]
                        if isinstance(value, str):
                            sheet.write_string(row, col, value, style[col])
                        else:
                            sheet.write(row, col, value, style[col])
                    stamp = datetime.fromtimestamp(record["stamp"], india).replace(tzinfo=None)
                    sheet.write_datetime(row, 6, stamp, style[6])
                if sheet is None:
                    sheet = book.add_worksheet(label)
                    sheet.set_column(0, 6, 23)
                    sheet.write_row(0, 0, columns, header)
                else:
                    sheet.autofilter(0, 0, row, 6)
            output.seek(0)
            return send_file(output, as_attachment=True, download_name=filename,
                             mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        except Exception:
            output.close()
            raise

    @app.get("/ops/payments")
    def payment_desk():
        page = max(1, min(request.args.get("page", 1, type=int), 1000000))
        size = 30
        payments = all_rows("""SELECT p.*, v.table_id, v.split, v.closed FROM payments p
            JOIN visits v ON v.id=p.visit_id
            ORDER BY (p.confirmed IS NULL AND v.closed IS NULL) DESC, p.id DESC
            LIMIT ? OFFSET ?""", (size + 1, (page - 1) * size))
        more = len(payments) > size
        payments = payments[:size]
        bill_items = {}
        visits = tuple({row["visit_id"] for row in payments})
        if visits:
            placeholders = ",".join("?" for _ in visits)
            for item in all_rows(f"""SELECT o.visit_id, i.* FROM items i JOIN orders o ON o.id=i.order_id
                WHERE o.status='Served' AND o.visit_id IN ({placeholders})
                ORDER BY o.id,i.id""", visits):
                bill_items.setdefault(item["visit_id"], []).append(item)
        return render_template("ops.html", tab="payments", payments=payments,
                               page=page, more=more, bill_items=bill_items, dish_photos=DISH_PHOTOS)

    @app.get("/ops/payments/<int:payment_id>/receipt")
    def receipt(payment_id):
        payment = one("""SELECT p.*, v.table_id, v.split, COALESCE(t.percent, 0) AS tip_percent
            FROM payments p JOIN visits v ON v.id=p.visit_id
            LEFT JOIN tips t ON t.visit_id=v.id
            WHERE p.id=? AND p.confirmed IS NOT NULL""", (payment_id,))
        if payment is None:
            abort(404)
        items = all_rows("""SELECT i.* FROM items i JOIN orders o ON o.id=i.order_id
            WHERE o.visit_id=? AND o.status='Served' ORDER BY o.id,i.id""", (payment["visit_id"],))
        subtotal = sum(item["qty"] * item["unit"] for item in items)
        tip = (subtotal * payment["tip_percent"] + 50) // 100
        return render_template("receipt.html", payment=payment, items=items, subtotal=subtotal,
                               tip=tip, paid_at=datetime.fromtimestamp(payment["confirmed"]))

    @app.get("/ops/tables")
    @app.get("/ops/kitchen")
    @app.get("/ops/orders")
    @app.get("/ops/floor")
    def floor():
        tab = request.path.rsplit("/", 1)[-1]
        if tab in ("orders", "kitchen"):
            active = " AND o.status IN ('Cooking','Ready')" if tab == "kitchen" else ""
            orders = [dict(row) for row in all_rows("""SELECT o.*, v.table_id FROM orders o
                JOIN visits v ON v.id=o.visit_id WHERE v.closed IS NULL""" + active + " ORDER BY o.id DESC")]
            attach_details(orders, kitchen=tab == "kitchen")
            return render_template("ops.html", tab=tab, orders=orders, dish_photos=DISH_PHOTOS)
        stamp = int(time())
        start = int(datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        tables = all_rows("""SELECT t.*,v.id AS visit_id,v.split,
            (SELECT COUNT(*) FROM orders o WHERE o.visit_id=v.id AND o.status='New') AS new_orders,
            (SELECT COUNT(*) FROM orders o WHERE o.visit_id=v.id AND o.status IN ('Cooking','Ready')) AS in_kitchen,
            (SELECT COUNT(*) FROM orders o WHERE o.visit_id=v.id AND o.status='Served') AS served_orders,
            (SELECT COUNT(*) FROM payments p WHERE p.visit_id=v.id AND p.confirmed IS NOT NULL) AS paid_parts,
            (SELECT COUNT(*) FROM calls c WHERE c.visit_id=v.id AND c.arrived IS NULL) AS waiting
            FROM tables t LEFT JOIN visits v ON v.table_id=t.id AND v.closed IS NULL ORDER BY t.id""")
        calls = all_rows("""SELECT c.*,v.table_id FROM calls c JOIN visits v ON v.id=c.visit_id
            WHERE v.closed IS NULL ORDER BY c.arrived IS NOT NULL,c.created DESC""")
        dispatch = next((call for call in calls if call["assigned"] and not call["arrived"]), None)
        payments = all_rows("""SELECT p.*,v.table_id,v.split FROM payments p JOIN visits v ON v.id=p.visit_id
            WHERE v.closed IS NULL ORDER BY p.confirmed IS NOT NULL,p.id DESC""")
        reviews = all_rows("""SELECT r.*,v.table_id FROM (
            SELECT visit_id,stars,note,created FROM reviews UNION ALL
            SELECT visit_id,stars,note,reviewed FROM guest_records WHERE reviewed IS NOT NULL
            ) r JOIN visits v ON v.id=r.visit_id
            ORDER BY r.created DESC LIMIT 12""")
        sales = one("SELECT COALESCE(SUM(amount),0) AS amount FROM payments WHERE confirmed>=?", (start,))["amount"]
        count = one("SELECT COUNT(*) AS count FROM orders WHERE created>=? AND status!='Declined'", (start,))["count"]
        origin = guest_origin() if tab == "tables" else ""
        links = {row["id"]: (origin or "") + url_for("guest", token=row["token"]) for row in tables}
        access = {}
        if tab == "floor":
            access = {r["id"]: r for r in all_rows("""SELECT v.id, c.code,
                (SELECT COUNT(*) FROM table_devices d WHERE d.visit_id=v.id AND d.expires>?) AS devices
                FROM visits v LEFT JOIN table_codes c ON c.visit_id=v.id AND c.expires>? AND c.failures<8
                WHERE v.closed IS NULL""", (stamp, stamp))}
        invites = {}
        if g.get("demo") and tab == "floor":
            # Floor polling renews only existing slots. Closing or revoking a
            # table deletes its slot, so it stays off until staff pair it again.
            due = all_rows("SELECT table_id FROM phone_invite WHERE expires<=?", (stamp,))
            if due:
                with write() as conn:
                    for row in due:
                        issue_phone_invite(conn, row["table_id"])
            invites = {r["table_id"]: r for r in all_rows("SELECT * FROM phone_invite")}
        return render_template("ops.html", tab=tab, tables=tables, access=access, calls=calls, dish_photos=DISH_PHOTOS,
                               invites=invites,
                               zone=dining_zone() if tab == "floor" else None,
                               payments=payments, reviews=reviews, sales=sales, count=count, links=links, wifi=guest_wifi() if tab == "tables" else None, guest_origin=origin, stamp=stamp, dispatch=dispatch)

    @app.post("/ops/action/<action>/<int:identifier>")
    def staff_action(action, identifier):
        tab = "floor"
        stamp = int(time())
        reward_action = action in ("reward-approve", "reward-reject")
        if reward_action:
            action = "send" if action == "reward-approve" else "decline"
            destination = url_for("reward_desk", **{key: request.args[key]
                for key in ("q", "table", "scope", "page") if key in request.args})
        with write() as conn:
            if action in ("send", "decline", "serve", "ticket"):
                tab = "kitchen" if action == "ticket" else "orders"
                order = one("""SELECT o.*, v.closed, om.member_id, om.redeemed FROM orders o
                    JOIN visits v ON v.id=o.visit_id LEFT JOIN order_members om ON om.order_id=o.id
                    WHERE o.id=?""", (identifier,))
                if order is None or (reward_action and not order["redeemed"]):
                    abort(404)
                status = order["status"]
                if reward_action and (order["closed"] is not None or status != "New"):
                    flash(f"Reward #{identifier} is no longer awaiting approval. No changes made.")
                    return redirect(destination)
                if order["closed"] is not None:
                    abort(404)
                if action == "send" and status == "New":
                    conn.execute("UPDATE orders SET status='Cooking',sent=? WHERE id=?", (stamp, identifier))
                    conn.execute("""INSERT INTO tickets
                        SELECT DISTINCT order_id,station,'Queued',? FROM items WHERE order_id=?""", (stamp, identifier))
                elif action == "decline" and status == "New":
                    conn.execute("UPDATE orders SET status='Declined' WHERE id=?", (identifier,))
                    if order["redeemed"]:
                        conn.execute("UPDATE members SET balance=balance+? WHERE id=?", (order["redeemed"], order["member_id"]))
                elif action == "serve" and status == "Ready":
                    conn.execute("UPDATE orders SET status='Served' WHERE id=?", (identifier,))
                    member = one("SELECT member_id FROM order_members WHERE order_id=?", (identifier,))
                    if member:
                        points = one("SELECT SUM(unit*qty) AS total FROM items WHERE order_id=?", (identifier,))["total"] // 10
                        conn.execute("UPDATE order_members SET awarded=? WHERE order_id=?", (points, identifier))
                        conn.execute("UPDATE members SET balance=balance+? WHERE id=?", (points, member["member_id"]))
                elif action == "ticket" and status == "Cooking":
                    station = request.form.get("station")
                    current = request.form.get("current")
                    if station not in STATIONS or current not in ("Queued", "Preparing"):
                        abort(400)
                    conn.execute("UPDATE tickets SET status=?,changed=? WHERE order_id=? AND station=? AND status=?",
                                 ("Preparing" if current == "Queued" else "Ready", stamp, identifier, station, current))
                    if not one("SELECT 1 FROM tickets WHERE order_id=? AND status!='Ready'", (identifier,)):
                        conn.execute("UPDATE orders SET status='Ready' WHERE id=?", (identifier,))
            elif action in ("assign", "arrive"):
                if action == "assign":
                    conn.execute("UPDATE calls SET assigned=? WHERE id=? AND assigned IS NULL AND arrived IS NULL AND visit_id IN (SELECT id FROM visits WHERE closed IS NULL)", (stamp, identifier))
                else:
                    conn.execute("UPDATE calls SET arrived=? WHERE id=? AND assigned IS NOT NULL AND arrived IS NULL AND visit_id IN (SELECT id FROM visits WHERE closed IS NULL)", (stamp, identifier))
            elif action == "confirm":
                if request.form.get("source") == "payments":
                    tab = "payments"
                conn.execute("UPDATE payments SET confirmed=? WHERE id=? AND confirmed IS NULL AND visit_id IN (SELECT id FROM visits WHERE closed IS NULL)", (stamp, identifier))
            elif action == "table-code":
                if not g.get("demo") and not dining_zone():
                    return redirect(url_for("location_settings"))
                table = one("SELECT id FROM tables WHERE id=?", (identifier,))
                if not table:
                    abort(404)
                visit = visit_for(table, create=True)
                conn.execute("DELETE FROM table_codes WHERE expires<=? OR failures>=8", (stamp,))
                conn.execute("DELETE FROM table_devices WHERE expires<=?", (stamp,))
                code = f"{secrets.randbelow(10**8):08d}"
                conn.execute("""INSERT INTO table_codes(visit_id,code,expires) VALUES(?,?,?)
                                ON CONFLICT(visit_id) DO UPDATE SET code=excluded.code,
                                expires=excluded.expires, failures=0""", (visit["id"], code, stamp + 300))
            elif action == "revoke-devices":
                if g.get("demo"):
                    conn.execute("DELETE FROM phone_invite WHERE table_id IN (SELECT table_id FROM visits WHERE id=? AND closed IS NULL)", (identifier,))
                conn.execute("DELETE FROM table_devices WHERE visit_id=?", (identifier,))
                conn.execute("DELETE FROM table_codes WHERE visit_id=?", (identifier,))
                flash("Ordering access removed. The bill and orders are unchanged.")
            elif action == "close":
                closed = conn.execute("UPDATE visits SET closed=? WHERE id=? AND closed IS NULL", (stamp, identifier))
                if closed.rowcount:
                    if g.get("demo"):
                        conn.execute("DELETE FROM phone_invite WHERE table_id IN (SELECT table_id FROM visits WHERE id=?)", (identifier,))
                    conn.execute("DELETE FROM table_devices WHERE visit_id=?", (identifier,))
                    conn.execute("DELETE FROM table_codes WHERE visit_id=?", (identifier,))
                    pending = all_rows("""SELECT om.member_id, om.redeemed, o.id FROM order_members om
                        JOIN orders o ON o.id=om.order_id WHERE o.visit_id=? AND om.redeemed>0
                        AND o.status NOT IN ('Served','Declined')""", (identifier,))
                    for item in pending:
                        conn.execute("UPDATE members SET balance=balance+? WHERE id=?", (item["redeemed"], item["member_id"]))
                        conn.execute("UPDATE orders SET status='Declined' WHERE id=?", (item["id"],))
                    flash("Table closed and ready for the next guests.")
            else:
                abort(404)
        if reward_action:
            if action == "send":
                flash(f"Reward #{identifier} approved and sent to the kitchen.")
            else:
                flash(f"Reward #{identifier} rejected. {order['redeemed']} points returned to the customer.")
            return redirect(destination)
        if g.get("demo") and action == "table-code":
            return redirect(url_for("customers", table_id=identifier))
        prefix = "/demo/" + g.demo if g.get("demo") else ""
        return redirect(f"{prefix}/ops/{tab}")

    # Mirror only service routes. Credentials, location, Wi-Fi and QR settings
    # are deliberately absent from the demo namespace.
    for rule in list(app.url_map.iter_rules()):
        if rule.endpoint in demo_views and not rule.rule.startswith("/demo/") and rule.rule != "/ops/tables":
            app.add_url_rule("/demo/<demo_id>" + rule.rule, rule.endpoint,
                             app.view_functions[rule.endpoint], methods=rule.methods - {"OPTIONS", "HEAD"})

    @app.cli.command("reset-password")
    def reset_password():
        from getpass import getpass
        password = getpass("New staff password: ")
        if not strong_password(password) or password != getpass("Confirm password: "):
            raise SystemExit("Enter matching, unique passphrases of 15–256 characters.")
        with write() as conn:
            conn.execute("INSERT INTO settings VALUES('password',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (generate_password_hash(password),))
            invalidate_staff_access(conn)
            conn.execute("UPDATE settings SET value=? WHERE key='secret'", (secrets.token_hex(32),))
        print("Password updated. Restart the server to invalidate existing sessions.")

    return app


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run the Saffron House restaurant app.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    options = parser.parse_args()
    create_app(announce=True).run(host=options.host, port=options.port)

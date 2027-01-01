<p align="center">
  <a href="https://saffron-house-ishant.vercel.app/">
    <img src="docs/social-preview.png" width="100%" alt="Saffron House — QR ordering and table service for restaurants. Open the live app.">
  </a>
</p>
<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-306998?style=for-the-badge&amp;logo=python&amp;logoColor=FFD343" alt="Python"></a>
  <a href="https://flask.palletsprojects.com/"><img src="https://img.shields.io/badge/Flask-292729?style=for-the-badge&amp;logo=flask&amp;logoColor=white" alt="Flask"></a>
  <a href="https://www.postgresql.org/"><img src="https://img.shields.io/badge/PostgreSQL-336791?style=for-the-badge&amp;logo=postgresql&amp;logoColor=white" alt="PostgreSQL"></a>
  <a href="https://developer.android.com/"><img src="https://img.shields.io/badge/Android-145746?style=for-the-badge&amp;logo=android&amp;logoColor=3DDC84" alt="Android"></a>
</p>
<p align="center">
  <a href="https://saffron-house-ishant.vercel.app/"><img src="https://img.shields.io/badge/Live%20Demo-66283B?style=for-the-badge&amp;logo=vercel&amp;logoColor=FFDA93" alt="Live Demo"></a>
  <a href="https://github.com/ishantitarmare2-hue/saffron-house/releases/download/v1.16/SaffronHouse-1.16.apk"><img src="https://img.shields.io/badge/APK%20Download-F1C77C?style=for-the-badge&amp;logo=android&amp;logoColor=49232E" alt="APK Download"></a>
  <a href="https://github.com/ishantitarmare2-hue/saffron-house/releases/latest"><img src="https://img.shields.io/github/v/release/ishantitarmare2-hue/saffron-house?style=for-the-badge&amp;label=Latest%20Release&amp;logo=github&amp;labelColor=49232E&amp;color=F1C77C" alt="Latest release"></a>
  <a href="https://github.com/ishantitarmare2-hue/saffron-house/releases/tag/v1.16"><img src="https://img.shields.io/github/downloads/ishantitarmare2-hue/saffron-house/v1.16/SaffronHouse-1.16.apk?displayAssetName=false&amp;style=for-the-badge&amp;label=APK%20Downloads&amp;logo=android&amp;logoColor=3DDC84&amp;labelColor=49232E&amp;color=145746" alt="APK downloads for v1.16"></a>
</p>

Guests scan a table card or [choose a table](https://saffron-house-ishant.vercel.app/customers), customise dishes and follow their order from the kitchen to the table. Staff review each order, coordinate four kitchen stations and confirm the bill in a password-protected workspace. The app serves six tables and works across phones, tablets and desktops.

![Saffron House dining menu with plated starters, search and dietary filters](docs/screenshots/menu.webp)

**[Guest experience](#guest-experience) · [Staff workspace](#staff-workspace) · [Games and rewards](#games-and-rewards) · [Android](#android) · [Local setup](#local-setup) · [Deployment](#deployment)**

> The live app connects to a shared restaurant database. Please use a [local copy](#local-setup) for test orders, service requests and payments. All screenshots below use sample visits.

## Guest experience

| Track an order | Play while waiting | Review the bill |
|:---:|:---:|:---:|
| ![Order with a kitchen countdown and preparation notes](docs/screenshots/orders.webp) | ![Six games and the guest's rewards balance](docs/screenshots/extras.webp) | ![Itemised bill for Table 03 with a ₹700 total](docs/screenshots/bill.webp) |

1. **Join a table.** Scan the menu QR code, type the short link or choose a table manually. Browse freely, then enter the 8-digit code from staff to order. Each phone needs a separate code. Guests at the same table share orders and a bill.
2. **Explore the menu.** The starter catalog includes 137 dishes. Search by name or filter by vegetarian and non-vegetarian dishes. Browse starters, mains, breads, drinks, desserts and ice cream. Mains include Bhaji, Dal, Rice & Biryani, Chapati & Paratha and Non-veg Curries.
3. **Customise a dish.** Open its photo to see pricing and allergen information. Choose a portion where available, select a spice level and leave kitchen notes. Change quantities on the menu or edit the basket before submitting. Paneer Makhani has an optional Mango Lassi deal.
4. **Follow preparation.** Orders progress through **Placed → Cooking → Ready → Served**. Each item retains its photo, quantity, portion, spice level, notes and price.
5. **Request service.** Call a waiter or request water, napkins or the bill. Follow each request through staff acceptance and arrival.
6. **Settle up.** Once all active orders are served, pay in full or split the bill two or three ways. Add an optional 5%, 10% or 15% tip and leave a five-star rating with feedback.

**Payment methods** include cash, UPI, bank transfer, card, Apple Pay and Google Pay. The app records a payment request. Staff collect payment separately and confirm it in the dashboard.

## Staff workspace

[Staff sign-in](https://saffron-house-ishant.vercel.app/ops/login) requires a staff password and email verification. Choose **Stay signed in for 24 hours** on a private device to reopen the workspace without either prompt. The deadline stays fixed. **Sign out** ends access immediately. Use **Verify once on a shared device** on shared equipment. On phones, the menu stays at the top and closes when staff select a section or tap outside it.

![Floor overview showing six tables and current service activity](docs/screenshots/floor.webp)

| Section | What staff can do |
|---|---|
| **Floor overview** | Use **Get code** for each phone. Codes expire after five minutes and work once. Hand them only to seated guests because the app does not check GPS. Monitor active tables, respond to service calls, review daily sales and recent ratings, and close a visit for the next party. |
| **Order desk** | Check dish photos, prices and preparation details, accept or decline orders and mark ready orders as served. |
| **Kitchen display** | Start and complete tickets for Tandoor, Curry, Drinks and Snacks. An order becomes ready when all its stations finish. |
| **Cancellations & refunds** | Request cancellation of a whole unserved order or one complete dish line from **Order desk**. Preparation pauses until the owner approves or rejects it. For a confirmed payment, request a partial or full refund from **Payments**. Only the owner can approve, reject or record a return. |
| **Sales analytics** | Review gross collections, completed refunds, net collections and approved cancellation counts by date. The Excel summary uses the same figures. |
| **Payments** | Review items, payer details, tips and payment methods. Confirm payment and print an itemised receipt. |
| **Rewards** | Search by rewards ID or quiz nickname, filter by table and visit, review points and decide pending redemptions. |
| **[Menu management](https://saffron-house-ishant.vercel.app/ops/menu)** | Add dishes, edit descriptions, sections, allergens, prices and kitchen stations, or mark dishes sold out. Upload JPEG, PNG and WebP photos from a browser or the Android photo picker in v1.13 and later. Delete removes a dish from ordering. Restore it from the Deleted filter, then select Make available. Existing order prices stay unchanged. |
| **Table QR codes** | Print all six cards or reprint one. Each card includes a table number, menu QR and short link. Configure guest Wi-Fi to add a join QR and manual connection details. |
| **Staff accounts** | The owner creates, changes and disables individual staff logins. Saving a role or password change revokes that account’s prior access. |
| **Account** | Change your password or sign out. The owner can use email recovery and end all other sessions. Staff can ask the owner for a reset. |

The owner can leave the sign-in email blank. Managers can manage service, the kitchen, menu, payments, rewards and table cards. Waiters can manage tables, regular orders and active visit payments. Chefs can update kitchen tickets. Only the owner can access customer exports, accounts and Wi-Fi settings. All access checks run on the server.

The first upgrade to individual accounts requires everyone to sign in again. Staff email codes require a verified Resend domain in `STAFF_MAIL_FROM`. The default test sender only supports the owner. Share new passwords privately. Avoid using trusted sign-in on shared terminals.

<details>
<summary><strong>See the order desk and kitchen display</strong></summary>

### Order desk
![Staff reviewing orders and dish details before sending them to the kitchen](docs/screenshots/desk.webp)

### Kitchen display
![Kitchen tickets grouped by preparation station](docs/screenshots/kitchen.webp)

</details>

## Games and rewards

Guests can play **Menu Match**, **Tic-Tac-Toe**, **Guess the Dish**, **Kitchen Echo**, **Word Scramble** and **Spice Trivia**. Each game has a leaderboard for comparing scores across tables.

- The first win in each game earns **20 points per player per visit**, up to **120 game points**. Replays can improve leaderboard scores.
- Served orders earn **1 point per ₹10**. Keep using the same browser or app to carry the balance across visits.
- Open **Extras → Rewards** before payment begins. Staff can **Approve** a request to send the free item to the kitchen or **Reject** it to return the points automatically.

| Masala Chai | Jalebi | Aloo Samosa | Mango Lassi |
|:---:|:---:|:---:|:---:|
| 100 points | 150 points | 200 points | 200 points |

<details>
<summary><strong>See a pending Masala Chai redemption</strong></summary>

![Rewards dashboard showing 120 points earned, 100 pending and 20 available, with Approve and Reject buttons](docs/screenshots/rewards.webp)

</details>

## Android

[**Download Saffron House 1.16 for Android**](https://github.com/ishantitarmare2-hue/saffron-house/releases/download/v1.16/SaffronHouse-1.16.apk) · [Release notes](https://github.com/ishantitarmare2-hue/saffron-house/releases/tag/v1.16) · Android 6.0 or later · Internet required

Starting with v1.9, the APK opens the Vercel app in Android WebView. The old default server switches automatically. Custom server addresses are preserved. Use **Home** to return to the start page, **Reload** to refresh or **Server** to connect to your own deployment. On iPhone, iPad and desktop, use the [web app](https://saffron-house-ishant.vercel.app/).

**v1.15 web update.** After approval, return funds outside the app and record the transaction or receipt reference once. The app does not move money. Never enter bank details or card numbers. Each refund is limited to the remaining amount of its payment share. Net collections include tips and subtract completed refunds on their recording date in India. Charts and average bill retain the original collections. Reprint the receipt to see the updated net payment.

**Android v1.14.** The hosted app includes individual staff roles, live menu availability, synchronized order tracking, dietary and allergen filters, six table QR links and owner sales analytics. On the default Vercel server, use **Table QR codes → Download PNG** or **Sales analytics → Export Excel** to choose a save location on your phone. Only owners can access sales analytics.

**Staff access on Android (v1.12 and later).** On your own phone, sign in inside the APK and choose **Stay signed in for 24 hours**. The app saves trusted access when a staff page opens and when you leave the app. After reopening or restarting the phone, tap **Open staff workspace**. The original deadline still applies. Signing out or clearing app data ends access on that device. Use the shared-device option on shared phones.

**In-app updates (v1.6 and later).** Install v1.6 or newer once from GitHub if you have an older build. The app checks for a newer stable release when it starts and hourly while in use. Tap **Updates** to check now, **Later** to hide the offer for a day, or **Update** to download it. Before opening the Android installer, the app verifies the file checksum, package, version and signing certificate. Android may ask you to allow installs from Saffron House. You confirm the installation yourself.

<details>
<summary>APK verification · SHA-256</summary>

```text
69d52f4bc64750de4cad21f00c9ca23fe01ab87d25df4d9cb7bbaceac3f543c6
```

</details>

## Local setup

The backend uses Python and Flask with Jinja templates, CSS and JavaScript. SQLite stores local data. The hosted version uses PostgreSQL through Psycopg.

Use Git and Python 3.13 with pip. From a terminal, clone the project and create a virtual environment.

```sh
git clone https://github.com/ishantitarmare2-hue/saffron-house.git
cd saffron-house
python -m venv .venv
```

Activate it with `.\.venv\Scripts\Activate.ps1` in Windows PowerShell or `source .venv/bin/activate` on macOS and Linux.

**Extract only the dish photos.** The archive also contains older templates and scripts. Extracting the entire archive over the checkout will overwrite the current interface.

```sh
python -m pip install -r requirements.txt
python -c "import zipfile; z=zipfile.ZipFile('web.zip'); z.extractall(members=[p for p in z.namelist() if p.startswith('static/dishes/')])"
python app.py --host 127.0.0.1
```

Open [localhost:8000](http://127.0.0.1:8000/). On first startup with a new SQLite database, the terminal prints a generated staff password unless you supplied `RESTAURANT_PASSWORD`. Save it privately. Keep `restaurant.sqlite3`, credentials and local configuration out of version control.

### Try a complete visit

Open [customer ordering](http://127.0.0.1:8000/customers) in one browser and [the staff dashboard](http://127.0.0.1:8000/ops/floor) in a separate browser profile. Place an order, send it from **Order desk**, finish each ticket in **Kitchen display**, then mark the order served. Request payment from **Bill**, confirm it in **Payments** and close the table.

For phone testing on a trusted local network, run `python app.py` and open **Table QR codes**. The app detects a local address. Connect the phone to the same network and scan a card. Reprint cards if the address or guest Wi-Fi credentials change.

### Tests and maintenance

Run `python -m unittest discover -v` to check game awards, redemptions, payment restrictions, staff reporting and duplicate or simultaneous decisions. Tests use temporary databases.

To reset a local staff password, stop the server, run `python -m flask --app app reset-password` and restart the server.

## Deployment

**Account storage.** Apply [staff_security.SCHEMA](staff_security.py) before the first serverless deployment with individual accounts. Grant SELECT, INSERT and UPDATE on `staff_accounts` and SELECT, INSERT and DELETE on `access_events` to each environment’s application role. Keep database backups private. Expired request counters are pruned as new attempts arrive.

**Menu storage for v1.13.** Apply the two additive tables in [catalog.SCHEMA](catalog.py) as the database owner before deploying to an existing serverless environment. Grant the application role SELECT, INSERT and UPDATE on `menu_changes` and SELECT and INSERT on `menu_photos`. Include both in backups. Photos are re-encoded as WebP and served publicly by hash. Replacing a photo or hiding a dish retains the old image in storage.

The [live app](https://saffron-house-ishant.vercel.app/) runs Flask and serves static assets on Vercel with Neon PostgreSQL. From a clean checkout, run `python build_preview.py --production` to assemble `.production-build` for deployment. For isolated testing, run `python build_preview.py` and deploy `.preview-build` as a protected preview. Use separate database credentials and session secrets for each environment. See [environment checks](vercel_settings.py) for the expected roles, databases and hostnames.

Keep the [Render blueprint](render.yaml) and [Dockerfile](Dockerfile) for rollback. Keep only one production deployment accepting orders at a time.

| Setting | Purpose |
|---|---|
| `DATABASE_URL` | Pooled Neon connection for the selected environment with TLS required. |
| `SAFFRON_PRODUCTION_ENDPOINT` or `SAFFRON_PREVIEW_ENDPOINT` | Expected Neon endpoint ID for this environment only. |
| `SAFFRON_SESSION_SECRET` | Random session signing secret of at least 32 characters. |
| `RESTAURANT_PUBLIC_URL` | Canonical production HTTPS origin for table links and recovery. Preview derives its own origin. |
| `STAFF_RECOVERY_EMAIL`, `RESEND_API_KEY`, `STAFF_MAIL_FROM` | Production inbox, Resend key and optional sender for sign-in codes and password resets. Keep the key out of previews. |
| `RESTAURANT_WIFI_NAME`, `RESTAURANT_WIFI_PASSWORD` | Optional guest Wi-Fi defaults until staff save settings in the dashboard. |

Before opening service, review the menu, prices, allergens, reward costs and preparation estimate in [app.py](app.py). Print a test card and verify that its menu opens the correct table.

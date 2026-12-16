# Weed Rater

Rate and rank cannabis strains with your friends. Each person scores what they tried (out of 10 by default), adds the company that grew or sold it, and leaves notes. The leaderboard ranks strains, strain + company combos, or companies by the crew's average.

- **Rate:** strain (autocompletes from about 19,500 strains), company (about 2,900 brands and breeders), form (flower, pre-roll, vape, concentrate, edible), overall score, optional breakdown (smell, taste, high, looks, burn), date, price and notes
- **Leaderboard:** sort by highest rated, most rated or newest, and filter by form. Click an entry to see everyone's scores and notes plus catalog info (type, THC, effects, flavours)
- **Strain finder:** search the whole catalog
- **Crew:** everyone's average and top pick. The admin can switch the scale to out of 5, 10 or 100, and old scores convert
- **Notes:** a shared board for tips and wishlists
- **Private by design:** only people with your crew code can see anything, and they only see nicknames, never emails or real names

It's a static site (plain HTML, no build step) hosted on GitHub Pages, with a free [Supabase](https://supabase.com) database for the shared ratings.

## Setup (about 10 minutes, once)

### 1. Turn on GitHub Pages
**Settings → Pages → Build and deployment**: choose *Deploy from a branch*, pick `main` and `/ (root)`, then save. After a minute the site is live at `https://<your-username>.github.io/weed-rater/`.

Until you finish step 3 it runs in **demo mode**, where ratings are saved in your browser only.

### 2. Create the database
1. Sign up at [supabase.com](https://supabase.com) and create a new project (the free tier is plenty).
2. Open [`supabase/schema.sql`](supabase/schema.sql) and **change the crew code on the last line** to your own secret.
3. In Supabase, go to **SQL Editor → New query**, paste the whole file and click **Run**. Running it again later is safe, for example to change the crew code.
4. **Authentication → URL Configuration**: set *Site URL* to your GitHub Pages address.
5. Optional, for less hassle: **Authentication → Sign In / Providers → Email** and turn off *Confirm email*, so friends can sign in right after creating an account.

### 3. Connect the site
In Supabase, open **Project Settings → API** (or the **Connect** button) and copy the *Project URL* and the *anon* / *publishable* key into [`config.js`](config.js):

```js
window.WEEDRATER_CONFIG = {
  supabaseUrl: "https://abcd1234.supabase.co",
  supabaseAnonKey: "eyJhbGciOi..."
};
```

Commit the change. The anon key is designed to be public, and the database rules in `schema.sql` are what keep strangers out. **Never** put the `service_role` / secret key in this repo.

### 4. Invite the crew
**Join first yourself:** the first person to join becomes the admin, who can change the scale and tidy up other people's posts. Then send friends the site link and the crew code. Each friend creates an account with any email and picks a nickname.

> Supabase pauses free projects after about a week with no visits. If that happens, open the project in Supabase and click *Restore*.

## The scraper

[`scraper/build_catalog.py`](scraper/build_catalog.py) builds `data/catalog.json` from two open, MIT-licensed datasets on GitHub:

- [kushyapp/cannabis-dataset](https://github.com/kushyapp/cannabis-dataset): strains (type, effects, flavours, breeder) and brands
- [Shannon-Goddard/cannabis-intelligence-database](https://github.com/Shannon-Goddard/cannabis-intelligence-database): about 15,700 strains scraped from seed banks in 2025 (breeder, THC, flavours)

It cleans up seed-shop names (for example "Humboldt Seed Co California Sour Diesel Strain Fem Photo" becomes "California Sour Diesel"), merges duplicates and keeps one compact file.

```bash
python3 scraper/build_catalog.py --out data/catalog.json
```

The **Refresh strain catalog** GitHub Action runs it on the 1st of each month and commits any changes. You can also run it by hand from the **Actions** tab. Anything missing from the catalog can still be typed in by hand when rating.

## Files

| File | What it is |
| --- | --- |
| `index.html` | The whole app |
| `config.js` | Your Supabase URL and anon key |
| `data/catalog.json` | Strain and company catalog (made by the scraper) |
| `scraper/build_catalog.py` | The scraper |
| `supabase/schema.sql` | Database tables, security rules and crew code |
| `vendor/supabase-2.120.0.js` | Supabase client library (MIT), stored here so the site doesn't depend on a CDN |

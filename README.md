<p align="center">
  <img src="assets/logo.svg" alt="Jozax" width="96" height="96">
</p>

<h1 align="center">Jozax</h1>

<p align="center">
  Helping UK charities claim the Gift Aid they are already owed.<br>
  <a href="https://jozax.com">jozax.com</a>
</p>

---

Every £100 a UK taxpayer gives to charity can become £125 through Gift Aid, yet hundreds of millions of pounds go unclaimed every year. Small, volunteer-run charities lose the most: their records are bank statements, cash envelopes and spreadsheets, not tidy CRM exports.

Jozax is building open source software to turn those messy records into compliant, audit-ready Gift Aid claims:

- **Donor declarations** collected properly for every way a charity receives money.
- **Audit-ready claims** where every line links back to a donation and a signed declaration.
- **Back-claims** for up to four years of missed Gift Aid.
- **Small Donations Scheme** (GASDS) top-ups on cash and contactless gifts of £30 or less.

## Status

Early days. Right now this repository holds the public website, a single static page in [`site/`](site/). The claims software will be developed here in the open as it grows.

## Repository layout

| Path | What it is |
|---|---|
| `site/index.html` | The jozax.com landing page (plain HTML and CSS, no build step) |
| `site/nginx.conf` | nginx server block used to serve the site (proxies `/api/lead` to the lead service) |
| `server/leads/` | Tiny lead capture service behind the "We'll get in touch" form: Python standard library only, saves to CSV, optional email alert via Resend |
| `assets/` | Logo and brand files |

## Running the site locally

No tooling needed. Open `site/index.html` in a browser, or serve the folder:

```bash
python3 -m http.server 8000 --directory site
```

## Deploying

The site is served by nginx from `/var/www/jozax.com`, with HTTPS from Let's Encrypt (certbot). To deploy, copy `site/index.html` to the web root on the server.

The lead service runs as a hardened systemd unit (`server/leads/jozax-leads.service`) from `/opt/jozax-leads/leads.py`, listening on `127.0.0.1:8787`. Leads go to `/var/lib/jozax-leads/leads.csv`. For an email alert per lead, put `RESEND_API_KEY=...` in `/etc/jozax/leads.env` and restart the service.

## Contact

Leave your email or book a call at [jozax.com](https://jozax.com/#contact).

## License

[MIT](LICENSE)

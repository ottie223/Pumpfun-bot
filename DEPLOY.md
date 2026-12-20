# otc-site

## Files
- index.html — the $OTC claim page
- CNAME — your custom domain (one line)

## Steps
1. New public repo `otc-site`, upload index.html + CNAME
2. Settings → Pages → branch `main`, folder `/` → Save
3. DigitalPlat: point the domain at GitHub Pages
   - CNAME record: <your-subdomain> → ottie223.github.io
   - or A records: 185.199.108.153, 185.199.109.153,
     185.199.110.153, 185.199.111.153
4. Wait ~10 minutes, open https://claimotc.dpdns.org

## Bot side
The CONNECT WALLET button opens
https://t.me/Pumpfun_tradingsniperbot?start=connect
The bot's main.py handles `?start=connect` by going straight to the
wallet-import screen. No new Render env vars needed.

# Station Lens

Station Lens scans EVE Online markets and ranks station trades by fees, liquidity and competition. From the cloned folder, run `node app.mjs` with Node.js 22+ installed. The app opens in your browser at http://127.0.0.1:48171. Select Demo and click Scan market to try fictional data without signing in. Use Quit to stop the server before closing the tab. Closing only the tab leaves the process running.

## NixOS

From this folder with nixpkgs on NIX_PATH, run:

    nix-build default.nix
    ./result/bin/station-lens

For a system configuration, copy this folder's default.nix and its referenced files into a station-lens subdirectory alongside configuration.nix and add (import ./station-lens { inherit pkgs; }) to environment.systemPackages. The package includes a desktop entry. Remove the user-local station-lens.desktop if switching to the packaged entry.

Alternatively run node app.mjs with Node 22+ and xdg-open. Run node test.mjs for scanner and allocation checks.

## Using the app

Choose a hub and shortlist size, then Scan market. Demo uses fictional prices. Live scans read all public regional order pages and select station orders with a positive spread. Priority is the geometric mean of buy and sell order counts times relative spread capped at 50%. Each shortlisted item requires one regional history request. Allow several minutes. The last successful live result is kept in $XDG_STATE_HOME/station-lens/last.json (default ~/.local/state/station-lens/last.json). On first run the app looks for ~/Projects/eve-market/jita.html. Check the displayed snapshot time before acting.

Enter your total available ISK, fees and volume assumptions. Capital is split by risk-adjusted weights across eligible items. The app uses a 20% per-item cap and 1% of average daily regional volume by default. Both are adjustable assumptions. Review the calculation notes below the table. Sorting or searching preserves the full plan. The app cannot submit orders.

Generate a standalone Jita snapshot with `node scan.mjs jita` and open jita.html in your browser. The CLI also produces the updated interactive dashboard.

## Liquidity and scan speed

Daily share estimates selling time. Set Max days above zero to enforce a sales horizon, or leave it at zero for unrestricted duration. Minimum orders applies separately to each side. Depth means open units within 2% of the best local price, including competing orders. Weekly trends use arithmetic means of reported daily averages. Older snapshots fall back to 30-day volume and omit missing metrics.

Weights multiply the square root of assumed daily ISK turnover by net ROI (capped at 100 percentage points), activity, book support and a penalty for volatility, weekly moves and above-average asks. Unused funds are redistributed subject to whole units, item caps and any time limit. These are heuristics, not fill predictions.

The app uses six workers, a rolling 95 market history requests per minute per local state directory, and an expiry-aware disk cache for history. Other endpoints use separate limits. If multiple clients share your IP they also share CCP's limits. References: [CCP rate limits](https://developers.eveonline.com/docs/services/esi/rate-limiting/), [EVE OS Markets](https://www.eveos.space/markets), [EVE University](https://wiki.eveuniversity.org/Trading).

## Competition monitoring

In the desktop app select Monitor every 6 min and keep the tab open. Each hub stores its previous shortlisted buy IDs and sampled interval counts in the local state directory. Rates use up to 24 hours of intervals 4–30 minutes long. The first scan uses recent open orders near the best prices. Hourly rates from short samples are noisy. Newly visible IDs include orders that may have been missed previously. Outbids are measured against the previous public best bid, not your personal order. The offline report does not collect observations.

Rank 1 is the highest score among qualifying candidates. Competition reduces both score and budget weight. The default penalty divides the prior weight by 1 + 0.35 × activity + 0.25 × ln(1 + best-bid units / daily volume). Activity starts with recent bids plus 0.4 × recent asks and shifts over 60 sampled minutes to hourly outbids + 0.2 × new buys + 0.4 × hourly ask drops. Competition % scales both penalties. Relist reserve is an optional cost scenario, not a prediction of fees.

## Import your character’s trading fees

Open Link EVE character in the desktop app. At https://developers.eveonline.com/ choose Manage Applications and register an application for desktop PKCE with callback http://127.0.0.1:48171/callback and both esi-skills.read_skills.v1 and esi-characters.read_standings.v1. Enter only the public client ID in Station Lens and authorize on CCP’s site. The app runs on local port 48171. Keep it running during authorization.

The import uses active Accounting and Broker Relations levels, raw faction standings and station-owner corporation standings. Sales tax starts at 7.5% and falls by 11% of base per Accounting level. NPC broker percentage is 3 − 0.3 × Broker Relations − 0.03 × faction standing − 0.02 × corporation standing. Manual fee edits apply until the next scan. Refresh via EVE SSO to update training or standings. Unlink deletes pilot.json. Access and refresh tokens are never saved to disk. Offline HTML reports do not support sign-in.

The history limiter counts retries and permits short bursts within the rolling window. It cannot see traffic from other devices, users or programs. The public ESI cache is stored under the local state directory. Run node test.mjs for isolated simulated tests.

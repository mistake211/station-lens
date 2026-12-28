Eve online Market Scanning tool.

Uncheck **Use budget** to browse without spending limits. This bypasses **Max per item** and **Recommended only** while keeping the other filters active. Allocation amounts show a dash. With **Max days** at zero, returns assume trades large enough for percentage fees to apply. A time limit uses the largest batch within that limit and includes minimum fees. Turning the budget back on restores your previous amounts.

Open **Risk filters…** above the calculation settings to edit thresholds and choose which warnings exclude rows. Clear **Show flagged items** to apply those exclusions. A single selected warning hides a row. Unselected warnings remain visible in **Risk flags**. Changes apply to the current snapshot without a rescan and do not reallocate the budget.

## Market Overview

Select a hub and click **Refresh order book** to browse all items with public orders at the station, including one-sided markets. The table shows best prices, units at those prices, order counts and gross spreads before fees. Search by name or type ID, sort by a heading, or select a market filter. Refreshing this view skips history requests and keeps the previous trading plan.

**Station Trading** also fills this overview before collecting regional history. Choose 500, 1,000, 2,500 or **All spreads** for deeper coverage. All spreads requests history for every item with a positive spread. With no cache, allow about 11 minutes per 1,000 items at the app's 95-request-per-minute pace. The order book is a snapshot from the start of the scan. Check fresh prices after a long scan. Cancelling retains the previous completed plan and any overview already loaded.

Detailed scans default to 500 items. Later selections are remembered.

## EVE character import

Click **Log in with EVE Online**. On first use, enter the public client ID of a native EVE application in **ESI setup**. You can also supply it through EVE_CLIENT_ID. Register the app at https://developers.eveonline.com/ with the following settings.

- Callback URL — `http://127.0.0.1:48171/callback`
- Read-only scopes — `esi-skills.read_skills.v1`, `esi-characters.read_standings.v1` and `esi-markets.read_character_orders.v1`
- Sign-in flow — authorization code with PKCE

Choose **Save and log in**. Select a character and approve access on CCP’s website. Keep Station Lens open. The app verifies the sign-in and reads the character’s skills and standings from ESI to calculate station fees. It stores the public client ID and imported character and fee data locally. It does not save access or refresh tokens. **Refresh or switch character** repeats the import. **Unlink** removes the imported data and resets fees to base rates while retaining the public application ID.

## My Orders

Enable `esi-markets.read_character_orders.v1` in your EVE application and sign in again. **My Orders** loads the connected character’s active buy and sell orders across all locations. Search by item, location or order ID. Buy and sell totals reflect the visible rows at their remaining quantities before fees. Unknown locations appear by ID.

Use **Refresh orders** for the latest ESI snapshot. EVE may cache responses. Station Lens renews authorization as needed while running and keeps orders and tokens in memory only. Sign in again after restarting to access private orders. Switching characters or unlinking clears the previous character's orders. This view cannot place, modify or cancel orders.

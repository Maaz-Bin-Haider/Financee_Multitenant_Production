# Financee Go on real phones: what to try

*24 December 2026. Not started. The app is finished on the `mobile-app` branch and was tried in Chrome and in the iPhone simulator. A camera, WhatsApp, a weak signal and an Android phone can only be tried on real phones.*

## Before you start

The camera and the share window work only at a secure address. So a separate copy is needed first, at an address of its own such as `test.financee-swisstech.com`, with made-up companies only. It has its own database and passwords, and the live system is not touched.

**This needs your separate yes**, because it uses your server and one new address in Cloudflare. When you say yes, you get the exact steps, and a user name for each of three made-up companies:

| Company | Keeps its stock |
|---|---|
| 1 | every item by serial number |
| 2 | by quantity only |
| 3 | some items by serial, others by quantity |

Take one iPhone and one Android phone. The whole list takes about half an hour for each phone.

## The list

Tick each line for each phone. Where something is not as described, take a screenshot and note the time.

**Opening it**

1. Open the address in Safari (iPhone) or Chrome (Android) and sign in.
2. Put it on the Home Screen: Share, then "Add to Home Screen" (iPhone); the menu, then "Install app" (Android). The icon is your logo, with "Financee Go" below it.
3. Close it and open it from the icon. There is no address bar, and you are still signed in.

**The camera**

4. New, New Sale, "Scan with the camera". Allow the camera. Scan the barcode of a real phone box, also in poor light. The number is added once, even if you hold the box there.
5. Refuse the camera once, in the phone's settings. The app says so, and typing still works.

**Sharing**

6. Save a sale. Press "Share PDF" and choose WhatsApp. The PDF arrives, is named "Sale_Invoice_…", opens, and shows the right company.
7. Share a report as a CSV and open it in Excel or Google Sheets.
8. Change the language to Urdu under All, and share the same invoice again. The letters are joined and read from the right.

**A weak signal**

9. Fill in a sale, switch on flight mode, and press Save. The app says there is no answer. Switch flight mode off: the app finds out by itself whether the sale was saved. It is in the list **once**.
10. Start a sale, let somebody call you, then go back to the app. The unfinished sale is still there.
11. Start a sale, close the app completely, and open it again. The unfinished sale is still there.

**Photos and files**

12. Save a purchase with a photo taken by the camera, and one with a PDF from the phone. Open both from the saved bill.

**Everyday use**

13. Switch between light and dark. Turn the phone's letters to large in its settings, then look at Home, a sale and a report.
14. Open five reports you use often, and compare one figure of each with the website.
15. In company 2, sell something by quantity. No number beginning with "AS-" appears anywhere.

**Safety**

16. Sign out, press the back button, and open the app again. Nothing of the last person is to be seen.
17. In the admin panel, press "Sign out of all devices" on the user's page. The phone asks for the password at the next tap.
18. Take the right to use the app away from the user. The phone says that the app is not switched on for them.

## Afterwards

Tell me which lines were not as described. The test copy can then be stopped, and removed when you say so.

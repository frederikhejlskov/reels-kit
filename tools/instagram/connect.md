# Connect Instagram for posting

Follow these steps only when the creator asks to connect. The creator clicks
through Meta's screens. Never ask for their Instagram or Facebook password.
Do not print, save or log the token or app secret. Do not put them in a shell
command. The account must be a professional creator or business account.

1. Ask the creator to connect the Instagram account to a Facebook Page in
   Instagram's account settings. They must manage that Page.
2. Ask them to open Meta for Developers, create a Business app, and add
   Facebook Login for Business and Instagram API access.
3. In the app dashboard, add their Facebook account as a tester if needed.
   Ask them to accept the invitation and sign in themselves.
4. In Graph API Explorer, select their app and request `pages_show_list`,
   `pages_read_engagement`, `instagram_basic`, `instagram_content_publish`
   and `instagram_manage_insights`. Generate a user token and grant access
   to the linked Page. The Page must allow content creation.
5. Ask the creator to open App settings, Basic in the app dashboard and
   find the app ID and app secret. Have them also open the user token from
   Graph API Explorer, so all three values are ready before continuing.
6. Tell the creator that three private windows will ask for the user token,
   app ID and app secret. They paste each value into its own window. Never
   ask them to paste a token or secret in chat. If they do, tell them it was
   exposed and to make a new one before continuing. Never repeat the value.
7. Run this command with the longest command time your tool allows (10
   minutes). Do not include credentials in it:

```
.tools/run python tools/instagram/ig.py connect
```

The windows hide their input. The tool exchanges the token and finds the
linked Instagram accounts. If it lists several, ask the creator which one to
use, then run `.tools/run python tools/instagram/ig.py connect <instagram-id>`
with the selected id. The tool stores the credentials in macOS Keychain.
Record the printed id as `instagram id: <id>` and the username as
`instagram username: <username>` in `profile.md`. Run `ig.py check`. Only if
it says `ok`, set `posting: api` in `profile.md` and record the request under
Changed defaults. Ask for a yes before each post. If connection fails, leave
posting by hand.

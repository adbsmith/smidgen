# AI assistants

You can connect Smidgen to an AI app, such as Claude, ChatGPT, or an app that
runs a model on your own computer. You can then ask it about what you eat in
plain words:

- "How much protein did I get yesterday?"
- "What have I been short on this month, and what would help?"
- "Log two scrambled eggs and a slice of toast for breakfast."
- "Add this protein bar from the photo of its label, and log one."
- "My granola says 230 calories on the new bag. Correct it in Smidgen."
- "Plan five dinners from my Mealie recipes that help with my iron, and put
  them on next week's meal plan."

Smidgen gives the app a set of tools, through a standard called MCP (the
Model Context Protocol). The app decides which to use, and the numbers come
from Smidgen, the same as on its own pages.

## Before you begin

- **Claude and ChatGPT need an address that works from the internet.** They
  reach Smidgen from their own servers, not from your computer or phone. Put
  Smidgen behind a reverse proxy with HTTPS, as in
  [Use HTTPS](deployment.md#use-https), and set `FORCE_HTTPS=true`, so the
  address Smidgen gives out starts with `https`. If you only reach Smidgen at
  home or over a VPN, see
  [If Smidgen is only on your own network](#if-smidgen-is-only-on-your-own-network).
- **The address can't have a port number in it**, such as
  `https://food.example.com:8443`, because Claude only uses the usual HTTPS
  port.
- **The proxy has to pass on everything**, including the paths `/mcp`,
  `/oauth/`, and `/.well-known/`. The examples in the deployment guide do.
- **Apps for models on your own computer** don't need any of this, as long as
  they can reach Smidgen. Ollama can't use tools from a server by itself, so it
  needs an app such as LM Studio, Open WebUI, or Goose.

## If Smidgen is only on your own network

If you only reach Smidgen at home, or over a VPN such as Tailscale, Claude's and
ChatGPT's servers can't reach it. **Settings > AI assistants** says so when the
address points to a private one. You don't have to put all of Smidgen on the
internet for them, though: the connector can have a public address of its own.
There, only AI apps get answers, and only to what they need. Smidgen's pages,
your sign-in, and everything else stay at your own address, which is also where
you say yes to each app.

1. Make a public address that leads to Smidgen, with a tunnel. A tunnel needs
   no open ports on your router.

   - **Cloudflare Tunnel,** if Cloudflare runs your domain: in the Cloudflare
     dashboard, go to **Networking > Tunnels**, create a tunnel, and run its
     connector as the dashboard shows, on a computer that can reach Smidgen.
     Then, under **Routes**, add a published application with a new name, such
     as `smidgen-ai.example.com`, and Smidgen's own address as the service URL,
     such as `http://192.168.1.20:8082`.
   - **Tailscale Funnel:** on the computer that runs Smidgen, run
     `tailscale funnel --bg 8082`. It gives an address that ends in `.ts.net`.
     See [Tailscale Funnel](https://tailscale.com/kb/1223/funnel).

1. Add the new address and the one you open Smidgen at to `.env`:

    ```bash
    CONNECTOR_URL=https://smidgen-ai.example.com
    WEBSITE_URL=https://smidgen.example.com
    ```

    If your `docker-compose.yml` is from before 0.3.1, also add these two lines
    under `environment:` in it:

    ```yaml
          - CONNECTOR_URL=${CONNECTOR_URL:-}
          - WEBSITE_URL=${WEBSITE_URL:-}
    ```

1. Run `docker compose up -d`. **Settings > AI assistants** now shows the new
   address, which ends in `/mcp`. Connect Claude or ChatGPT with that one.

When you connect an app, your browser goes to your own address to ask you. So
connect from a phone or computer that can reach it, such as one on your VPN.

## Connect Claude

1. In Smidgen, open **Settings > AI assistants**, and copy the address. It
   ends in `/mcp`.
1. In Claude, on the web or in the desktop app, open
   [Plugins](https://claude.ai/plugins), choose **Add**, and add a custom
   connector. On some accounts that's **Custom**, then **Web**.
1. Name it Smidgen, paste the address, and continue. Claude finds out how to
   sign in by itself, so keep what it picks.
1. Choose **Connect**. Claude sends you to Smidgen, which asks whether to
   connect Claude. Sign in first if Smidgen asks you to.
1. Leave **Make changes** checked if Claude may log food, add foods and
   recipes, and add meals to Mealie's meal plan. Then choose **Connect**, and
   you're back in Claude.

The connector then also works in Claude's phone apps. The free plan has room
for one custom connector. On a Team or Enterprise plan, an owner of the
organization adds the connector first, and each person then connects it to
their own Smidgen account.

## Connect ChatGPT

1. In Smidgen, open **Settings > AI assistants**, and copy the address.
1. In ChatGPT, go to [chatgpt.com/plugins](https://chatgpt.com/plugins),
   choose **Add**, and create a custom MCP server.
1. Paste the address, and choose OAuth to sign in.
1. ChatGPT sends you to Smidgen, which asks whether to connect it. Choose
   whether it may make changes, and choose **Connect**.

On some ChatGPT plans, an app you add can only read. ChatGPT can then answer
questions about your diary, but not log food.

## Connect an app on your computer

Apps that sign in with OAuth, the way Claude does, only need the address. For
the others, make a key:

1. In Smidgen, open **Settings > AI assistants**, and pick **Another app**
   under **How to connect an app**.
1. Say which app it's for, choose whether it may make changes, and press
   **Make a key**. Smidgen shows the key only once.
1. Give the app the address, and a header called `Authorization` with the
   value Smidgen shows, which starts with `Bearer`.

In LM Studio, for example, open **Program > Install > Edit mcp.json**, and add
Smidgen:

```json
{
  "mcpServers": {
    "smidgen": {
      "url": "https://food.example.com/mcp",
      "headers": { "Authorization": "Bearer YOUR_KEY" }
    }
  }
}
```

An app on your own network can also use Smidgen's address there, such as
`http://192.168.1.20:8082/mcp`. Pick a model that's good at using tools; small
models often aren't.

## What the app can do

| It can | Such as |
|---|---|
| Read your diary | A day's food and totals, or the averages over several days |
| Read your targets | Each nutrient's goal or limit, and your diet and allergies |
| See what you're short on | The same list as Smidgen's own page for it, with foods that would help |
| Look up foods and recipes | A food's nutrients, and whether it fits your diet |
| Check a plan | The nutrients of meals you're thinking of, before you eat them |
| Read Mealie | Its recipes and its meal plan |

With **Make changes**, it can also:

- Log food, in a meal on any day
- Remove food that's logged
- Add a food that Smidgen doesn't have, from its nutrition label, from the
  nutrition facts that its maker or restaurant publishes, or from what you
  tell it
- Add a recipe made of foods in Smidgen, which works out its nutrients
- Correct a food or recipe, with the same rules as on the website: the ones
  that you added, or any if you're an admin, but not a USDA food
- Add a meal to Mealie's meal plan

It can't change your targets, profile, or diet, or delete foods and recipes,
and it can't remove anything from Mealie. Smidgen tells the app which tools
change something, to use them only for what you asked, to log food only when
you've said what you ate, and to tell you what it will add, with its numbers
and where they came from, before it adds a food or recipe. When it corrects a
food or recipe, what's already in your diary stays as it was, unless you ask
it to correct that too. Like the ones you add yourself, foods and recipes that
an app adds are there for everyone who uses your Smidgen, and you can change
them on their pages.

## Plan meals with Mealie

This needs a [connection to Mealie](deployment.md#connect-mealie). The app can
read Mealie's recipes and meal plan, but it only knows a recipe's nutrients
once you've brought it over, under **Recipes > From Mealie**. Bring over the
recipes you cook often, then ask something like:

- "Which of my recipes would help most with fiber?"
- "Plan lunches for next week that keep me under my sodium limit, and check
  them before you add them to the meal plan."

Meals go on the meal plan of the Mealie user whose token Smidgen has, so
everyone using this Smidgen shares that meal plan.

## Your privacy

- What the app asks Smidgen for goes to the app. With Claude or ChatGPT, that
  means their servers, where their privacy policies apply. A model on your own
  computer keeps it there.
- An app only sees the diary of the person who connected it. Other people with
  an account connect their own apps.
- An app stays connected as long as you use it at least every 90 days.

## Disconnect an app

Open **Settings > AI assistants**, and press the trash can next to the app. It
can't use Smidgen from then on. Remove the connector in the app, too.

## If something doesn't work

- **Claude or ChatGPT can't reach Smidgen.** On a phone that's not on your
  Wi-Fi or VPN, open the address from **Settings > AI assistants**, with `mcp`
  at the end replaced by `.well-known/oauth-protected-resource`, such as
  `https://food.example.com/.well-known/oauth-protected-resource`. It should
  show a line of text that starts with `{"resource":`, with the address ending
  in `/mcp` after it. If that address starts with `http:`, set
  `FORCE_HTTPS=true`. If the page doesn't open, Smidgen isn't on the internet:
  see [If Smidgen is only on your own network](#if-smidgen-is-only-on-your-own-network). If you only let some addresses reach Smidgen, Anthropic
  lists the ones Claude connects from on its
  [IP addresses](https://platform.claude.com/docs/en/api/ip-addresses) page.
- **"This request to connect an app has expired."** Saying yes has to happen
  within 15 minutes. Go back to the app and connect again.
- **"The app couldn't be connected."** Remove the connector in the app and add
  it again.
- **The app can read, but not log food.** It was connected without changes.
  Disconnect it in Smidgen, and connect it again with **Make changes** checked.
  In ChatGPT, it can also be the plan.
- **An app is in the list twice.** Some apps sign up again each time they
  connect. Disconnect the one that hasn't been used lately.

AI apps can still get things wrong in what they say, even with Smidgen's
numbers. Check anything important in the diary. Like Smidgen's targets, the
answers aren't medical advice.

# Changelog

What's new in each version of Smidgen, with the newest first. Every version before 1.0 is a beta. The [deployment guide](docs/deployment.md#update-the-app) explains how to update.

<!-- What's under "Not released yet" becomes the notes of the next release. An
     item is one long line, because GitHub keeps line breaks in release notes. -->

## 0.4.1 (2026-12-31)

**iPhone app:** It hasn't changed, so you don't have to install it again.

- **Newer packages:** The server and the website use newer versions of the packages they're built on, and the image has the latest security fixes for Python and the operating system. Nothing looks or works differently.

## 0.4.0 (2026-12-23)

**iPhone app:** It hasn't changed, so you don't have to install it again.

- **More than one serving size:** A food can have several serving sizes now, such as 2/3 cup (55 g) and 1 bag (440 g), each with what it weighs. Press **Add a serving size** under the first one, which takes the place of **Other measures** at the bottom of the form. When you log a food, each unit says what it weighs, such as cup (83 g). A serving size in ounces or grams, such as 1 oz or 30 g, now stays the food's serving size, rather than turning into 100 g.
- **More units to log in:** Smidgen now works out every unit it can from a food's own measures. A food that has a cup can also be logged by the tablespoon and teaspoon, and one that pours, such as milk or oil, by the fluid ounce and milliliter. Anything with a weight can be logged in pounds and kilograms, too. A measure such as "cup, chopped" gives "tbsp, chopped", because chopping changes how much fits in a spoon. Drinks can be logged by the cup, tablespoon, teaspoon, and liter, as well as in ml and fl oz. Recipes can use all of these units for their ingredients.
- **AI apps can add and change foods and recipes:** An AI app that you've let make changes can now add a food that Smidgen doesn't have, from its nutrition label, from the nutrition facts its maker or restaurant publishes, or from what you tell it. It gives the amounts in one serving, the way a label does, and Smidgen turns a "% Daily Value" into an amount, as its own form does. It can also add a recipe made of foods in Smidgen, which works out the nutrients. Smidgen asks the app to tell you what it will add first. Like the foods and recipes you add yourself, they're there for everyone who uses your Smidgen, and you can change them on their pages. An app can also correct a food or recipe, with the same rules as the website: the ones you added, or any if you're an admin, but not a USDA food. What's already in your diary stays as it was, unless you ask it to correct that too. Apps you've already connected with changes allowed can do all of this.

## 0.3.1 (2026-12-22)

**iPhone app:** It hasn't changed, so you don't have to install it again.

- **AI apps when Smidgen is only on your own network:** If you reach Smidgen only at home or over a VPN such as Tailscale, Claude and ChatGPT can't reach it, so connecting them failed. You can now give the connector a public address of its own, with a tunnel such as Cloudflare Tunnel or Tailscale Funnel, without putting the rest of Smidgen on the internet: at that address, only AI apps get answers, and you still say yes to each one at your own address. Set the new address as `CONNECTOR_URL` and your own as `WEBSITE_URL`. If your `docker-compose.yml` is from an earlier version, add the two lines for them that [the guide](docs/ai-assistants.md#if-smidgen-is-only-on-your-own-network) shows. **Settings > AI assistants** also says now when Smidgen's address is a private one.

## 0.3.0 (2026-12-22)

**iPhone app:** It hasn't changed, so you don't have to install it again.

- **AI assistants:** You can now connect Claude, ChatGPT, or an app for a model on your own computer to Smidgen, and ask it about what you eat in plain words, such as how much protein you had yesterday or what you've been short on this month. If you let it make changes when you connect it, it can also log food for you, and plan meals from your Mealie recipes that cover what you're short on and put them on Mealie's meal plan. Smidgen never changes anything else in Mealie. Claude and ChatGPT need an `https` address for Smidgen that works from the internet. Open **Settings > AI assistants** to start, and see [AI assistants](docs/ai-assistants.md) for each app's steps.

## 0.2.0 (2026-12-21)

**iPhone app:** It hasn't changed, so you don't have to install it again.

- **What each nutrient does:** Press a nutrient on the day's label, and it now says in a few sentences what the nutrient does, where you get it, and what's worth knowing about it. For vitamins, minerals, and omega-3s, it links to the fact sheet that the US National Institutes of Health writes about it.
- **Diet and allergies:** Under **Settings > Diet and allergies**, you can say whether you're vegetarian, vegan, or pescatarian, what you're allergic to or avoid, such as peanuts, gluten, or pork, and any other foods you don't eat. The foods that would help with what you're short on then leave out what doesn't fit. Smidgen goes by the names of foods and what recipes are made of, so to be safe it also leaves out what it can't tell, such as scanned products and most dishes. Always check the label.

## 0.1.1 (2026-12-20)

This version fixes two things in the first beta.

**iPhone app:** It hasn't changed, so you don't have to install it again.

- **Missing foods come by themselves:** Some of the USDA's servers send an incomplete file. A new installation that got one went without a few hundred foods until it was restarted. Now it asks for them again a minute later, and goes on until it has them all. If the USDA can't be reached at all, it also keeps trying.
- **The day's Nutrition Facts label no longer has a weight next to the date:** It was how much everything you ate that day weighed, but the label didn't say so, and foods without a weight were left out.

## 0.1.0 (2026-12-20)

This is the first version of Smidgen, and a beta. Smidgen is a food diary that runs on your own server, in the spirit of Cronometer: it counts vitamins and minerals, not just calories.

**iPhone app:** It's new, too. It isn't in the App Store, so you [install it from a Mac](docs/iphone-app.md).

### What it does

- **Food diary:** Search about 13,000 foods and restaurant dishes from the USDA, or type a whole meal at once. Each food has up to 58 nutrients.
- **Targets:** Calories from your body, activity, and goal, a range for protein, carbs, and fat, and the recommended amount of each vitamin and mineral for your age and sex.
- **What you're short on:** The nutrients you've had too little of lately, and foods that would help.
- **Supplements:** They're kept apart from your meals, so you can see how much comes from food.
- **Barcodes:** Scan a product, and its label comes from Open Food Facts.
- **Recipes:** Make your own, or bring them over from Mealie.
- **Phone health data:** Steps, active calories, weight, and workouts from Apple Health or Health Connect.
- **In the iPhone app:** Photograph a nutrition label or a meal, tell Siri what you ate, and have your food in Apple Health.

### Before you start

- **Updates keep a copy of your diary.** When a new version changes the database, the server first makes a copy, so you can go back. It's on the same disk, so make [your own backups](docs/deployment.md#back-up-your-data), too.
- **A photo of a meal is a guess.** Check the amounts, because they can be far off. This takes an iPhone 15 Pro or later with iOS 27.
- **With a free Apple Account, the iPhone app stops opening after 7 days.** To go on, install it again from the Mac. Your settings stay.
- **Android phones haven't been tried yet.** Sending health data from Health Connect has only been tested with made-up data. If you use it, please say how it goes.

If something doesn't work, [open an issue](https://github.com/adbsmith/smidgen/issues).

# User guide

This guide explains how to use Smidgen. For installing it, see the
[deployment guide](deployment.md).

## Set your targets

The first time you sign in, the app asks for your sex, birth date, height, and
weight, how active you are, and whether you want to lose, keep, or gain weight.
You can skip this, and change it later under **Settings > Profile and goal**.

- **Calories** start from what your body uses at rest (the Mifflin–St Jeor
  equation), times a factor for your activity, plus or minus your goal. About a
  pound a week is 550 calories a day. The target doesn't go below 1,200
  calories for women or 1,500 for men, and doesn't aim for weight loss if
  you're under 19, pregnant, breastfeeding, or already light for your height.
- **Protein, carbohydrate, and fat** make up those calories between them, so
  each has a range. Carbohydrate should be 45% to 65% of your calories, and fat
  20% to 35%. Protein starts at 20% and can go up to 35%. If you change the
  split in your profile, the ranges follow it: carbohydrate and fat can be 5
  points more or less than you set, and protein starts at your share.
- **Saturated fat, added sugars, and sodium** only have a most. There's nothing
  to reach.
- **Vitamins and minerals** are the recommended amounts for your age and sex.
- **Without a profile,** you get the general amounts that food labels use, for
  2,000 calories.

To set the least or the most of something yourself, open **Settings > Daily
targets** and press the nutrient.

The calories are an estimate. If your weight doesn't go the way you expect
after a few weeks, change the target by 100 or 200 calories.

## Log what you eat

1. In the diary, press **+** next to a meal. On a phone, the large **+** picks
   the meal from the time of day, and you can change it at the top.
1. Pick a food you've had before, or search for one. The **+** next to a recent
   food logs it right away, with the same amount as last time.
1. Fill in how much you had. Amounts can be written as `1.5`, `1 1/2`, or `1½`.
1. Press **Add**.

To change or delete something, press it in the diary. To log for another day,
use the arrows or press the date.

If you know roughly how many calories something had but not what was in it,
press **Just log calories**. If today looks like yesterday, press **Copy
yesterday** on an empty day.

Search finds everyday names such as "egg", "brown rice", or "pad thai" first.
The USDA's own names are longer: "Egg, whole, cooked, hard-boiled" is a boiled
egg. Pick the raw or the cooked version to match how you measured it.

### Log a whole meal at once

You can also type a whole meal in the search box, or dictate it with your
phone's keyboard: "two eggs, toast with butter, and a large coffee".

1. Press **Find each food in this**, above the results.
1. Check the foods and amounts. To change a food, press its name. If some of it
   was heard wrong, press **Change this**.
1. Press **Add to breakfast**.

It knows amounts such as "a cup and a half of rice" and "8 oz steak", sizes such
as "large fries", and when it was, as in "last night I had pizza". If you don't
say how much you had, you get the amount that people usually have.

### Log restaurant food

The USDA's foods include about 5,000 that people name in its surveys, such as
burritos, pad thai, and lasagna, also from restaurants and fast food chains.
They're an average of how a dish is made, and your restaurant may use more oil
or a larger plate. So if it lists its calories, go by those: change the amount
until they're about right.

A few dishes aren't there, such as butter chicken. Smidgen then picks something
close to it and asks **Is this the right food?**

## Scan a barcode

Press the barcode button next to the search box. You can:

- hold the barcode in front of the camera,
- take a photo of it, or pick one, or
- type the number.

The live camera only works when the app has an `https` address, which is a rule
of browsers. A photo works either way.

The first scan of a product looks it up in Open Food Facts, which people like
you fill in, so check the numbers against the label. After that it's on your
server.

If a product isn't there, or without its calories, you can add it from its
label, and its barcode works from then on. If something else that's on every
label is missing, such as the sodium, Smidgen says so before you log it. Fill it
in once, and it's there the next time. If the label doesn't say it either, save
the product as it is, and Smidgen stops asking.

## Add your own foods

Open **Foods > New food** and copy the label. In the [iPhone
app](iphone-app.md#photograph-a-label), you can photograph the label instead,
and only check the numbers.

- **Serving size** is what the label says, such as `2/3 cup (55 g)`. Each unit
  in it is a way to log the food, so give all that the label does, with a `/`
  between them: `1 oz (28 g / about 23 almonds)`. Smidgen works out more from
  them, such as tablespoons from a cup, and ounces from grams. Without a
  weight, you can only log the food by the serving.
- **Vitamins and minerals** can be typed as a percentage, such as `15%`, the
  way labels show them.
- **Leave out** what the label doesn't say. The app then knows that it's
  missing, which isn't the same as zero.

USDA foods can't be changed. To correct one, open it, press **Copy**, and
change the copy.

## Log your supplements

Vitamins, fish oil, and the like have their own section in the diary, below
**Snacks**.

1. Press **+** next to **Supplements**, and then **Create a supplement**. You
   only do this once for each one.
1. Copy its label: the serving, such as 1 softgel or 2 gummies, and how much of
   each nutrient is in it. Amounts can be typed as `15%` or `2000 IU`, too.
1. Press **Add supplement**, and say how many you took.

From the next day on, **Add again** under **Supplements** logs the same ones
with one press.

Supplements count toward your day like food does. When some of a nutrient came
from them, the line under it has two shades: the darker part is food, and the
lighter part is supplements. Press the nutrient for the amounts.

For vitamin E, niacin, folate, and magnesium, the upper limit doesn't count
what's naturally in food. Smidgen compares it with your supplements alone.

To move something that you've added as a food before, open it under **Foods**,
press **Change**, and check **This is a supplement**. To move it on the days
where it's already logged, check **Also correct it where it's already logged**.

## Read the Nutrition Facts

Not every number is something to reach, so there are three kinds of targets:

| On the right, it says | What it means | For example |
|---|---|---|
| A percentage, such as **67%** | Have at least this much. More is fine. | Fiber, vitamins, minerals |
| **Under 28 g** | Have less than this. There's nothing to reach. | Saturated fat, added sugars, sodium |
| **55–96 g** | Land between these two | Protein, carbohydrate, fat |

The line under each nutrient shows how far along you are, and its color how
you're doing:

| What you see | What it means |
|---|---|
| A black line | You're on the way there, or under the limit |
| A green line and a check mark | You've had enough, or you're in the range |
| A red end and **Over 96 g** | You've had more than that. The red part is what's too much. |
| A mark on the line | Where a range begins. It ends where the line does. |
| **+** after an amount | Some foods have no data for this nutrient, so the real amount is probably higher |
| **No data** | None of the day's foods have data for it, which isn't the same as none |
| A line in two shades | The lighter part came from [supplements](#log-your-supplements) |

Many vitamins and minerals have an upper limit as well. It's often far above
what you need, so it only shows once you're over it.

Calories don't turn green or red. They're an estimate, and whether more or less
is good depends on your goal.

Press a nutrient to read what it does and where you get it, and to see which
foods it came from and which ones have no data for it. For vitamins, minerals,
and omega-3s, **More from the NIH** opens the fact sheet that the US National
Institutes of Health writes about it.

Products from a barcode usually only have what's on their label, so a day with
many of them can look lower in vitamins than it was.

Omega-3 has two lines below its total. The recommended amount is only for
**ALA**, the kind in plants such as walnuts, flaxseed, and canola oil. **EPA and
DHA** are in fish. They have no recommended amount, so a fish oil capsule
doesn't make up for missing ALA here.

## Make a recipe

1. Open **Recipes > New recipe**.
1. Add each ingredient with its amount. Use the raw version of anything you
   weigh before cooking; here, "rice" means uncooked rice.
1. Fill in how many servings it makes.
1. If you've weighed the finished dish, fill in **Weight when cooked**. You can
   then log it by weight as well as by the serving.

Recipes show up when you search for a food. A recipe can also be an ingredient
of another one.

When you change a food or a recipe, what you've already logged stays as it was.
To correct that too, check **Also correct it where it's already logged**.

## Bring over a recipe from Mealie

This needs a [connection to Mealie](deployment.md#connect-mealie). Open
**Recipes > From Mealie** and pick a recipe. There are two ways to get its
nutrients:

- **Its ingredients:** the app matches each one to a food and works out the
  weight. Gray rows need a look, for example because a "pack" could weigh
  anything. Ingredients without an amount, such as "salt to taste", are left
  out unless you fill one in. If the recipe also comes with nutrition facts,
  the app shows how close the two are.
- **Its nutrition facts:** quicker, but with few vitamins and minerals.

The app remembers which foods you pick and what a pack weighs, so the next
recipe needs less checking. If a recipe changes in Mealie, open it here and
press **Import it again from Mealie**.

## See trends

**Trends** shows your calories and any nutrient over 7 days to a year, and your
weight and steps if [your phone sends them](phone-health.md). Longer times are
shown by the week.

Averages only count days with food logged, so a day you forgot doesn't pull
them down. The label on the same page shows your average day, which says
more about vitamins than any single day: nobody needs all of them every day.

### What you're short on

**Trends** and today's diary also say what you've had too little of lately.
Press that for the whole list:

- **What you're short on** compares your average of the last two weeks with your
  targets. It needs three days with all your meals logged, and leaves out days
  with less than half of your calories.
- **What would help** has foods for all of it together, each in a normal
  portion: what you've eaten before, your recipes, and everyday foods. To log
  one, press it. For foods with a lot of one nutrient, press that nutrient.
- **Covered by your supplements** has what you'd be short on without them.
- **Can't tell** has the nutrients that most of what you ate has no data for. A
  low number means nothing there.

Having 80% of a target counts as enough, because the recommended amounts are
more than most people need. And this is only about what's in your diary: whether
your body is short of something, only a test can tell.

### Leave out what you don't eat

Under **Settings > Diet and allergies**, say whether you're vegetarian, vegan,
or pescatarian, tick what you're allergic to or avoid, such as peanuts, gluten,
or pork, and type any other foods, such as "mushrooms, kiwi". **What would
help** then leaves out every food that doesn't fit. You can still find and log
any food.

Smidgen goes by the names of foods and what recipes are made of, so it errs on
the safe side:

- It leaves out what it can't tell: scanned products, foods you added yourself,
  most dishes, and recipes with any of those in them.
- Bread from a store counts as having milk, eggs, soy, and sesame, because it
  often does.
- The words you type count wherever they're in a food's name, or in a recipe's
  ingredients: "corn" leaves out popcorn too. Words shorter than four letters,
  like "pea", only count on their own.
- Coconut isn't counted as a tree nut. Type "coconut" if you avoid it.

Always check the label of what you buy.

## Put it on your phone's home screen

- **Android (Chrome):** open the app's address, then pick **Add to Home
  screen** from the menu.
- **iPhone (Safari):** open the app's address, press **Share**, then **Add to
  Home Screen**.

With an `https` address, it then opens like an app of its own. On Android, you
can also press and hold its icon to add a food or scan a barcode straight away.

If you have a Mac, you can install the [iPhone app](iphone-app.md) instead. Its
scanner works without `https`, it reads labels from a photo, it takes meals from
a photo or through Siri, and it exchanges data with Apple Health.

## Ask an AI app

You can connect an AI app, such as Claude or ChatGPT, to ask it about what you
eat, have it log food, or plan meals with your Mealie recipes. See
[AI assistants](ai-assistants.md).

## Let other people use it

Admins can add people under **Settings > People**. Everyone has their own
diary, targets, phone data, and AI apps. Nobody else can see those in the app,
not even an admin.
Foods and recipes are shared. Only the person who added one, or an admin, can
change it.

If someone forgets their password, an admin can set a new one on the same page.

## Download your diary

Under **Settings > Your data**, you can download everything you've logged as a
CSV file, for a spreadsheet: one with a row for each food, and one with a row
for each day, which includes supplements. An empty cell means there's no data,
not zero.

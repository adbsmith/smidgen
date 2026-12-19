# iPhone app

Smidgen has an app for the iPhone. It shows your own server, like the website
does, and adds what a website can't do:

- **Photos of meals:** the iPhone lists the dishes in front of you and guesses
  the amounts. You check them, and add them to your diary.
- **Siri:** say what you ate. Siri tells you the calories, and adds it to your
  diary once you agree.
- **Photos of labels:** it reads the Nutrition Facts of a product that nobody
  has added to Open Food Facts, or the Supplement Facts of your vitamins.
- **Barcodes:** it scans with the iPhone's own camera, which also works when
  your server doesn't use HTTPS.
- **From Apple Health to your diary:** steps, active calories, weight, and
  workouts.
- **From your diary to Apple Health:** the food you log, with its calories,
  vitamins, and minerals.

![The diary in the app, a scanned product, Apple asking what Smidgen may read and write, and the result of the first sync](images/iphone.png)

It isn't in the App Store. You install it from a Mac with Xcode, which is free.

> [!NOTE]
> The app is a prototype. It's tested with a real server in the simulators for
> iOS 18, 26, and 27. Those have no camera, no Apple Intelligence, and no voice
> for Siri, and they get no updates in the background. Check these first on your
> own iPhone.

## Before you begin

You need:

- A Mac with [Xcode](https://apps.apple.com/app/xcode/id497799835) 26 or later.
- An iPhone with iOS 17 or later, and its cable. For photos of meals, it takes
  [more than that](#log-a-meal-from-a-photo).
- An Apple Account. A free one is enough, with
  [a limit](#with-a-free-apple-account).
- A Smidgen server that the iPhone can reach. To use it away from home, you need
  [HTTPS](deployment.md#use-https) or a VPN such as Tailscale or WireGuard.

## Switch your server to the app's branch

For now, the app and the server's part of it aren't in the main version, but on
a branch called `iphone-app`.

1. In the server's folder, make a [backup](deployment.md#back-up-your-data). The
   branch changes the database, and the main version can't open it after that.

    ```bash
    docker compose exec -T smidgen python -m app.manage backup > smidgen-before.db
    ```

1. Switch to the branch, and restart:

    ```bash
    git fetch
    git switch iphone-app
    docker compose up -d --build
    ```

To go back to the main version, put the backup back. What you logged after it is
gone then.

```bash
docker compose down
git switch main
docker compose build
docker compose run --rm -T smidgen python -m app.manage restore < smidgen-before.db
docker compose up -d
```

## Install the app

1. On the Mac, get the code and open the project:

    ```bash
    git clone --branch iphone-app https://github.com/adbsmith/smidgen.git
    open smidgen/ios/Smidgen.xcodeproj
    ```

1. In Xcode, open **Xcode > Settings > Accounts**, and add your Apple Account.

1. In the list on the left, select **Smidgen** at the top. Under **Targets**,
   select **Smidgen**, then **Signing & Capabilities**. For **Team**, choose
   your name.

1. Connect the iPhone, and choose it at the top of the window, where it says
   which device to run on.

1. Press **Run** (the triangle). The first time, the iPhone wants two things:

    - **Developer Mode:** turn it on in **Settings > Privacy & Security >
      Developer Mode**. The iPhone restarts.
    - **Your trust:** in **Settings > General > VPN & Device Management**,
      select your Apple Account, and press **Trust**.

1. Open Smidgen on the iPhone, and type in your server's address, such as
   `192.168.1.20:8082`. Allow it to find devices on your local network: that's
   how it reaches a server at home.

1. Sign in.

### With a free Apple Account

Apple puts a limit on apps that are installed with a free account: they stop
opening after 7 days. To go on, connect the iPhone to the Mac and press **Run**
again. Your settings stay, and whatever Apple Health collected in between is
sent then. You can have up to three apps installed like this.

With a membership in the
[Apple Developer Program](https://developer.apple.com/programs/), which costs
$99 a year, an app works for a year.

### Update it

The app and your server belong together, so update both:

1. On the server:

    ```bash
    git pull
    docker compose up -d --build
    ```

1. On the Mac, run `git pull` in the `smidgen` folder, connect the iPhone, and
   press **Run** in Xcode again. Your settings and everything that's waiting on
   the iPhone stay.

## Log a meal from a photo

Your iPhone can look at a photo of your meal, and list the dishes and drinks on
it with a guess of how much there is of each. Smidgen then looks each one up
among its own foods, which include
[restaurant dishes](user-guide.md#log-restaurant-food). So the nutrients are the
USDA's, and only the names and amounts are a guess.

You need:

- An iPhone 15 Pro or later with iOS 27.
- Apple Intelligence, which you turn on in **Settings > Apple Intelligence &
  Siri**.
- The app, installed with Xcode 27.

To log a meal:

1. In the diary, press **+**, and then the camera next to the search box.
1. Take a photo of everything you're having, and press **Use Photo**. To pick
   one you took earlier, close the camera, and press **Choose a photo**.
1. Check the foods. To change one, press its name.
1. Check the amounts, and add what a photo can't show, such as oil, butter, or
   sugar.
1. Press **Add to lunch**.

![The iPhone looking at a photo, the foods it found, and the page before they're added](images/iphone-photo.png)

Expect to correct something most of the time. The names are the easy part. How
deep a bowl is, or what's under the sauce, isn't on the photo, so amounts can be
far off. For a dish you eat often, a [recipe](user-guide.md#make-a-recipe) is
more exact.

To get to the camera without opening the app first, say "Siri, log my meal in
Smidgen".

## Tell Siri what you ate

1. Say "Siri, tell Smidgen what I ate".
1. Siri asks what you had. Answer in your own words: "a chicken burrito bowl
   with guacamole and a large Diet Coke".
1. Siri tells you what that comes to, and asks whether to add it. Say yes, or
   press **Add**.

![The shortcut asking what you had, the foods with their calories and a button to add them, and the confirmation](images/iphone-siri.png)

If something isn't right, say no. The meal then opens in the app the next time,
where you can correct it.

Say how much you had if you know it, such as "two slices" or "an 8-ounce steak".
Otherwise it takes a usual portion. You can also say when it was: "last night I
had pizza" goes into yesterday's dinner.

This takes iOS 18 or later. With Apple Intelligence, the iPhone makes out the
foods itself, and can follow longer sentences. Without it, your server looks for
foods and amounts in what you say, so keep it simple.

To type or dictate a meal without Siri, use the
[search box](user-guide.md#log-a-whole-meal-at-once) in the app.

### Use the Action button

Open **Settings > Action Button**, swipe to **Shortcut**, and pick one of the
two from Smidgen:

- **Photograph a Meal** opens the camera.
- **Say What You Ate** asks what you had.

Both are in the Shortcuts app as well, where they can take a photo or a text
from another action.

### Log a meal away from home

A photo and Siri also work while your server is out of reach, but Siri can't
tell you the calories then. The meal waits on the iPhone, and opens the next
time the app gets to your server. Until you add or discard it, it's at the top
of the diary, under **A meal to check**.

## Photograph a label

When a product has no barcode, or Open Food Facts doesn't know it, the iPhone
can read its label. This works on every iPhone with the app.

1. In the diary, press **+**, and then **Photograph a label**. If there's a
   barcode, scan it first: if it isn't known, the app offers to photograph the
   label, and the barcode works from then on.
1. Fill the picture with the label, and press the button. To use a photo you
   took earlier, close the camera, and press the button next to **Photograph
   the label**.
1. Check each number against the photo. They're in the order of the label, and
   next to each one is the line it was read from. The top says what was hard to
   read, and what wasn't found.
1. At the end, type in a name, and press **Add food**. Then say how much you
   had.

![The app offering to photograph the label of an unknown product, reading the label, and each number next to its line on the photo](images/iphone-label.png)

If a scanned product is known, but something that's on every label is missing,
the app says what, with a button to photograph the label. That only fills in
what's missing and corrects what's different, so check it before you save.

It's made for labels in the US and Canada, and knows most others in English or
French. It also reads Supplement Facts, and puts those under
[Supplements](user-guide.md#log-your-supplements).

For a sharp photo, hold the label flat and still, in good light. Around a can or
a bottle, turn it so that the amounts are in the middle. If the camera doesn't
get it sharp, take the photo with the iPhone's Camera app, and choose it here.

## Connect Apple Health

1. In the app, open **Settings > Phone health data**, and press **Connect Apple
   Health**.
1. The iPhone asks what Smidgen may read and write. Press **Select All**, or
   pick what you want. Then scroll to the end, and press **Continue**.
1. It asks how much to share. With **All Recorded Data and Future Data**, your
   diary gets the last year. With **Past 30 Days and Future Data**, it begins
   there. Press **Allow**.

Before iOS 27, there's only one step: press **Turn On All**, then **Allow**.
That shares everything.

The first sync sends up to a year of steps, active calories, weights, and
workouts, and adds the food of the last 30 days to Apple Health. After that, the
app syncs when you open it and when you log something. In between, iOS wakes it
up when Apple Health has something new, about once an hour at most.

On the same page, you can let your weight and active calories
[set your targets](phone-health.md).

If you sent data from this iPhone in another way before, such as with Health
Auto Export, turn that off.

## What goes where

| To your server | |
|---|---|
| Steps and active calories | A total for each day. Apple Health counts steps once, even if the iPhone and a watch both took them. |
| Weight | Each one you record |
| Workouts | Name, time, active calories, and distance |

| To Apple Health | |
|---|---|
| Each food and supplement you log | Name, time, and 37 nutrients: calories, carbohydrate, fiber, sugars, protein, cholesterol, caffeine, total fat and three kinds of fat, 13 vitamins, and 13 minerals |

Apple Health has no place for the other nutrients, such as omega-3, added
sugars, trans fat, choline, and amino acids. Water isn't sent, because
Smidgen's number includes the water inside foods.

The diary knows the day and the meal, but Apple Health wants a time. If you log
a meal around when people usually eat it, it gets the time you logged it.
Otherwise breakfast is at 8:00, lunch at 12:30, snacks at 15:30, and dinner at
18:30. Supplements get the time you logged them, or 8:00 on another day. Food
you plan ahead is added once that time has come.

If you change or delete something in the diary, the app does the same in Apple
Health. This goes back 30 days; older days stay as they are.

## Privacy

Your data goes from the iPhone to your server and back, and nowhere else. The
app connects to your server with a key that can do two things: send health data,
and read what you've logged. To cut it off, for example if you lose the iPhone,
delete the key on the website under **Settings > Phone health data**.

Photos of meals stay on the iPhone. The app has them looked at by the part of
Apple Intelligence that runs on the iPhone itself, and only sends your server
the names and amounts of the foods. It deletes a photo once you've added or
discarded the meal.

The iPhone also reads labels by itself. It sends your server the text on the
photo, not the photo.

What you tell Smidgen through Siri goes to your server, with the website's
sign-in. Siri itself may also send what you say to Apple, like anything else you
ask it.

Plain HTTP only works with addresses on your own network, such as `192.168.1.20`
or `nas.local`. iOS doesn't let the app use it for anything else.

To remove the food from Apple Health, open the Health app, press your picture,
then **Apps > Smidgen > Delete All Data from "Smidgen"**.

## If something doesn't work

**Xcode refuses HealthKit.** Apple lists it as available for free accounts, but
some people still get an error about it, or about its entitlements. Under
**Signing & Capabilities > HealthKit**, turn **Background Delivery** off and on
again. If that doesn't help, leave it off: the app then syncs when you open it,
and now and then in between. If Xcode still refuses, delete **HealthKit** there.
Everything but Apple Health works without it.

**The server can't be reached.** Open the same address in Safari on the iPhone.
If it works there, check that **Settings > Apps > Smidgen > Local Network** is
on.

**There's no camera next to the search box.** That button comes from your
server, so update the server first: run `git pull`, and then `docker compose up
-d --build`. If it's still missing, the iPhone can't recognize food. See [what
it takes](#log-a-meal-from-a-photo).

**There's no "Photograph a label".** Update both the server and the app, as in
[Update it](#update-it). This one needs a new version of each.

**Numbers on a label are missing or wrong.** Press the camera at the top to
photograph it again, from closer up and without a reflection or a shadow on it.
What the second photo shows replaces what you have, and the rest stays. So if a
label doesn't fit on one photo, take two.

**Siri doesn't know what to do.** Open the app once after you install it, and
say its name: "Tell Smidgen what I ate".

**Siri wants to send a message.** "Tell" can sound like that. Say "Log what I
ate in Smidgen" instead.

**Siri says you have to sign in.** Open the app, and sign in there. Siri uses
the same sign-in.

**Steps or weights are missing.** Apple doesn't tell apps what they aren't
allowed to read, so Smidgen can't tell you. In the Health app, press your
picture, then **Apps > Smidgen**, and turn everything on. For weights and
workouts from before that, disconnect Apple Health in Smidgen and connect it
again. If you chose **Past 30 Days and Future Data**, older ones stay away.

**It only syncs when I open it.** iOS decides when an app may run in the
background. It does so less for apps you don't open often and in Low Power Mode.
It doesn't at all after you swipe the app away in the app switcher, or with
**Settings > General > Background App Refresh** turned off.

**The server has a new address.** In the app, choose **Use another server** and
type in the new one. Then open **Settings > Phone health data**, disconnect
Apple Health, and connect it again. Nothing is added twice.

**The app doesn't open anymore.** The 7 days are over. See
[With a free Apple Account](#with-a-free-apple-account).

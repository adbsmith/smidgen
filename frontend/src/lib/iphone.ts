/**
 * The iPhone app, when this page is open in it.
 *
 * The app shows these same pages, and adds what a website can't do: read
 * barcodes with the phone's own camera, tell what's in a meal from a photo or
 * from words, and exchange data with Apple Health. A page asks for something
 * by name and gets an answer. The other side of this is
 * ios/Smidgen/Bridge.swift.
 */

export interface AppleHealth {
  /** False on a device without Apple Health, or when the app was installed without permission for it */
  available: boolean;
  /** Whose diary it's connected to, on which server, and with which key there */
  connected: { person: string; server: string; token_id: number } | null;
  syncing: boolean;
  last: {
    at: string;
    /** What went to the server, such as "14 step counts, 1 weight" */
    sent: string;
    /** How many foods were put into Apple Health */
    added: number;
  } | null;
  /** What went wrong the last time, for people */
  problem: string | null;
}

/** A food in a meal, the way the phone makes it out */
export interface SeenFood {
  name: string;
  amount: number;
  /** Such as "cup", "slice", or "piece" */
  unit: string;
  /** What all of it weighs together, which is always a guess */
  grams: number;
}

/**
 * A meal that isn't in the diary yet, from a photo or from what someone told
 * Siri. It stays on the phone until it is, and only shows here.
 */
export interface WaitingMeal {
  id: string;
  /** When it was, in UTC */
  at: string;
  /** What's in it, in a few words */
  title: string;
  /** Empty if the phone couldn't make sense of the words */
  foods: SeenFood[];
  /** A small copy of the photo, as a data: address */
  picture?: string | null;
  /** What someone said */
  words?: string | null;
  /** Just taken, with Siri or the Action button, and never opened here */
  fresh: boolean;
}

/** The text on a label, as the phone reads it, and where each piece is */
export interface LabelPhoto {
  /** The part of the photo that has text, as a data: address */
  photo: string;
  /** How large that part was, which the corners are measured in */
  width: number;
  height: number;
  /**
   * Everything that was read, each time the phone looked. Corners are x and y
   * of the top left, top right, bottom right, and bottom left.
   */
  looks: { text: string; corners: number[] }[][];
}

export interface WaitingMeals {
  /** Whether this app can read labels. Older ones leave it out. */
  labels?: boolean;
  /** Whether this iPhone can tell foods on a photo apart */
  ready: boolean;
  /** Why it can't right now, if someone can do something about that */
  problem: string | null;
  waiting: WaitingMeal[];
}

// Apps that are on people's phones already call meals "photos", so that's what these are called here
type Question =
  | { ask: 'scan' | 'photos' | 'health' | 'sync' | 'disconnect' | 'food-changed' | 'change-server' }
  | { ask: 'photograph' | 'label'; from: 'camera' | 'library' }
  | { ask: 'describe'; words: string }
  | { ask: 'photo-done'; id: string }
  | { ask: 'connect'; token: string; token_id: number; person: string };

interface Handler {
  postMessage(question: Question): Promise<unknown>;
}

const handler = () =>
  (window as { webkit?: { messageHandlers?: { smidgen?: Handler } } }).webkit?.messageHandlers?.smidgen;

/** If the app can't do it, this fails with a sentence for people that says why. */
const ask = <Answer>(question: Question) => handler()!.postMessage(question) as Promise<Answer>;

const app = {
  /** Opens the camera. Null if it was closed without reading anything. */
  scan: async () => (await ask<string | null | undefined>({ ask: 'scan' })) || null,
  waitingMeals: () => ask<WaitingMeals>({ ask: 'photos' }),
  /** Takes or picks a photo of a meal. Gives its ID, or null if it was closed without one. */
  photograph: async (from: 'camera' | 'library') =>
    (await ask<string | null | undefined>({ ask: 'photograph', from })) || null,
  /** Photographs a label, or picks a photo of one, and reads it. Null if it was closed without one. */
  label: async (from: 'camera' | 'library') => (await ask<LabelPhoto | null | undefined>({ ask: 'label', from })) || null,
  /** The foods in what someone typed. Null if this phone can't tell, or the app is older than this. */
  describe: async (words: string) =>
    (await ask<SeenFood[] | null | undefined>({ ask: 'describe', words }).catch(() => null)) ?? null,
  /** The meal is in the diary or isn't wanted, so the phone can forget it */
  mealDone: (id: string) => void ask({ ask: 'photo-done', id }).catch(() => {}),
  health: () => ask<AppleHealth>({ ask: 'health' }),
  connect: (token: string, tokenId: number, person: string) =>
    ask<AppleHealth>({ ask: 'connect', token, token_id: tokenId, person }),
  sync: () => ask<AppleHealth>({ ask: 'sync' }),
  disconnect: () => ask<AppleHealth>({ ask: 'disconnect' }),
  /** Apple Health gets to match the diary shortly after */
  foodChanged: () => void ask({ ask: 'food-changed' }).catch(() => {}),
  changeServer: () => void ask({ ask: 'change-server' }).catch(() => {}),
};

/**
 * The key the app uses, if it's one of this server's. Keys are numbered on
 * each server, so another server's key could have the number of someone
 * else's phone here.
 */
export const keyHere = (status: AppleHealth | undefined) =>
  (status?.connected?.server === window.location.origin ? status.connected.token_id : null);

/** The app around this page, or null in a browser */
export const iphoneApp = () => (handler() ? app : null);

/** What the app calls out when something from Apple Health has arrived */
export const HEALTH_NEWS = 'smidgen:health';

/** What the app calls out when there's another meal to check, or one less */
export const MEAL_NEWS = 'smidgen:photos';

/** What the app calls out when Siri has put something in the diary */
export const DIARY_NEWS = 'smidgen:diary';

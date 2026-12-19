/**
 * The iPhone app, when this page is open in it.
 *
 * The app shows these same pages, and adds what a website can't do: read
 * barcodes with the phone's own camera, tell what's on a photo of a meal, and
 * exchange data with Apple Health. A page asks for something by name and gets
 * an answer. The other side of this is ios/Smidgen/Bridge.swift.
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

/** A food on a photo. Both the name and the amount are the phone's guess. */
export interface SeenFood {
  name: string;
  amount: number;
  /** Such as "cup", "slice", or "piece" */
  unit: string;
  /** What all of it weighs together */
  grams: number;
}

/** A photo of a meal that isn't in the diary yet. The photo stays on the phone, and only shows here. */
export interface MealPhoto {
  id: string;
  /** When it was taken, in UTC */
  at: string;
  /** What's on it, in a few words */
  title: string;
  foods: SeenFood[];
  /** A small copy, as a data: address */
  picture: string;
  /** Just taken, with Siri or the Action button, and never opened here */
  fresh: boolean;
}

export interface MealPhotos {
  /** Whether this iPhone can tell foods on a photo apart */
  ready: boolean;
  /** Why it can't right now, if someone can do something about that */
  problem: string | null;
  waiting: MealPhoto[];
}

type Question =
  | { ask: 'scan' | 'photos' | 'health' | 'sync' | 'disconnect' | 'food-changed' | 'change-server' }
  | { ask: 'photograph'; from: 'camera' | 'library' }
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
  photos: () => ask<MealPhotos>({ ask: 'photos' }),
  /** Takes or picks a photo of a meal. Gives its ID, or null if it was closed without one. */
  photograph: async (from: 'camera' | 'library') =>
    (await ask<string | null | undefined>({ ask: 'photograph', from })) || null,
  /** The photo is in the diary or isn't wanted, so the phone can forget it */
  photoDone: (id: string) => void ask({ ask: 'photo-done', id }).catch(() => {}),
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

/** What the app calls out when there's another photo, or one less */
export const PHOTO_NEWS = 'smidgen:photos';

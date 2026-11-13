/**
 * The approver's signing key (§5.5): generated in this browser, kept in
 * localStorage, public half registered with POST /api/keys.
 *
 * Honest limit, as the spec says: the key lives in browser storage, not in
 * hardware. Clearing site data makes a new key; approvals already made stay
 * verifiable, because the API keeps every public key it registered.
 */
import type { PendingApproval, SignedApproval } from "@contracts/schemas";
import { api, isApiError } from "@/lib/api";
import { fromBase64Url, generateKeyPair, sha256Hex, signActionHash, type StoredKeyPair } from "@/lib/sign";

const STORAGE_KEY = "helios.signing-key.v1";
const KEY_LABEL = "HeliOS UI";

let pair: StoredKeyPair | null = null;
let keyId: string | null = null;

function readStored(): StoredKeyPair | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (typeof parsed !== "object" || parsed === null) return null;
    const { secretKey, publicKey } = parsed as Record<string, unknown>;
    if (typeof secretKey !== "string" || typeof publicKey !== "string") return null;
    if (fromBase64Url(secretKey).length !== 32 || fromBase64Url(publicKey).length !== 32) return null;
    return { secretKey, publicKey };
  } catch {
    return null;
  }
}

async function keyPair(): Promise<StoredKeyPair> {
  if (pair) return pair;
  pair = readStored();
  if (!pair) {
    pair = await generateKeyPair();
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(pair));
    } catch {
      // Private window or blocked storage: the key works until this tab closes.
    }
  }
  return pair;
}

/**
 * Register the public key and return its id. Always asks the API, because
 * `helios.py reset` wipes registered keys: a 201 gives a new id, a 409
 * KEY_EXISTS carries the existing one in `details.key_id`.
 */
export async function registerKey(): Promise<string> {
  const { publicKey } = await keyPair();
  try {
    const created = await api.createKey({ label: KEY_LABEL, public_key: publicKey }, { silent: true });
    keyId = created.key_id;
  } catch (error) {
    const existing = isApiError(error) && error.code === "KEY_EXISTS" ? error.details.key_id : undefined;
    if (typeof existing !== "string") throw error;
    keyId = existing;
  }
  return keyId;
}

/** The registered key id, if this tab has one yet. */
export function currentKeyId(): string | null {
  return keyId;
}

/** The public key, base64url. Safe to show; it is what the API stores. */
export async function publicKey(): Promise<string> {
  return (await keyPair()).publicKey;
}

/** Thrown when the canonical string the API sent does not hash to the action hash it sent. */
export class HashMismatchError extends Error {
  constructor() {
    super("The action hash does not match what the API says is being signed. Nothing was signed.");
    this.name = "HashMismatchError";
  }
}

/**
 * Sign the action hash only: no key registration, no API call. The hash is
 * recomputed from the canonical string first, so the signature is over what
 * the screen shows.
 */
export async function signPending(pending: PendingApproval): Promise<string> {
  if ((await sha256Hex(pending.canonical)) !== pending.action_hash) throw new HashMismatchError();
  const { secretKey } = await keyPair();
  return signActionHash(pending.action_hash, fromBase64Url(secretKey));
}

/**
 * Sign a bare action hash with this browser's key (gate actions: the API sends
 * the hash without a canonical string). Same message format as `signPending`.
 */
export async function signHash(actionHash: string): Promise<string> {
  const { secretKey } = await keyPair();
  return signActionHash(actionHash, fromBase64Url(secretKey));
}

/** The body for POST /api/proposals/{id}/approve. */
export async function signApproval(pending: PendingApproval): Promise<SignedApproval> {
  const signature = await signPending(pending);
  return {
    proposal_id: pending.proposal_id,
    action_hash: pending.action_hash,
    key_id: await registerKey(),
    signature,
  };
}

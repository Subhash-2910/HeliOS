/**
 * Byte-exact check of the browser half of signing against the server.
 * Run with `pnpm test` (Node's built-in test runner, no extra dependency).
 *
 * The action hash and the 83-byte message are the contract vector in
 * contracts/canonical.md, pinned on the server by
 * api/tests/unit/test_canonical.py (DOC_ACTION_HASH). The expected signature
 * and public key were produced by the server's library (PyNaCl) from the
 * RFC 8032 test key below, so a pass here means the server verifies what the
 * browser signs. Ed25519 is deterministic: same key and message, same bytes.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  fromBase64Url,
  generateKeyPair,
  publicKeyOf,
  sha256Hex,
  signActionHash,
  signedMessage,
  toBase64Url,
} from "./sign.ts";

const DOC_CANONICAL =
  '{"db":"helios_demo","expires_at":"2026-11-14T03:40:00Z","linked":{"orders":0},"params":[],"proposal_id":"prop_01J8EXAMPLE","row_ids":[4784,4785],"rows_digest":"79bd9c72644387e6badec98508ec807deaeb58985c261632545520788c87f543","sql":"DELETE FROM customers WHERE id IN (4784, 4785)","table":"customers","v":1}';
const DOC_ACTION_HASH = "a6c27427e83a1fddbf6cf2c12bd22a21e6ba4880f1f619a4fe764676c00a3003";

/** RFC 8032 section 7.1, test 1. A published test key, never a real one. */
const TEST_SECRET_KEY = "nWGxne_9WmC6hEr0kuwsxERJxWl7MmkZcDusAxyuf2A";
const TEST_PUBLIC_KEY = "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo";
/** PyNaCl: SigningKey(seed).sign(canonical.signed_message(DOC_ACTION_HASH)).signature */
const SERVER_SIGNATURE =
  "CRm9I8iD7oTmC2lKmqYbrZZsIO6tFUNwY93a7bxLHC_78a0QyrTWuEySEuNaEL4eqLbtrnu7ae_i5a3M442LCQ";

test("the canonical string hashes to the contract action hash", async () => {
  assert.equal(await sha256Hex(DOC_CANONICAL), DOC_ACTION_HASH);
});

test("the signed message is the 83 ASCII bytes of the contract", () => {
  const message = signedMessage(DOC_ACTION_HASH);
  assert.equal(message.length, 83);
  assert.equal(new TextDecoder().decode(message), `HELIOS-APPROVAL-v1\n${DOC_ACTION_HASH}`);
});

test("the signature is byte-identical to the server library's", async () => {
  const secretKey = fromBase64Url(TEST_SECRET_KEY);
  assert.equal(toBase64Url(await publicKeyOf(secretKey)), TEST_PUBLIC_KEY);
  const signature = await signActionHash(DOC_ACTION_HASH, secretKey);
  assert.equal(signature, SERVER_SIGNATURE);
  assert.equal(signature.length, 86); // 64 bytes, base64url, no padding
});

test("anything that is not a 64-hex action hash is refused", async () => {
  const secretKey = fromBase64Url(TEST_SECRET_KEY);
  await assert.rejects(signActionHash("not-a-hash", secretKey));
  await assert.rejects(signActionHash(DOC_ACTION_HASH.toUpperCase(), secretKey));
});

test("base64url round-trips without padding", () => {
  const bytes = new Uint8Array([0, 1, 250, 251, 252, 253, 254, 255]);
  const text = toBase64Url(bytes);
  assert.ok(!/[+/=]/.test(text));
  assert.deepEqual(fromBase64Url(text), bytes);
});

test("a generated key pair has a 32-byte public key that matches its secret", async () => {
  const pair = await generateKeyPair();
  assert.equal(fromBase64Url(pair.publicKey).length, 32);
  assert.equal(toBase64Url(await publicKeyOf(fromBase64Url(pair.secretKey))), pair.publicKey);
});

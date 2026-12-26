import assert from "node:assert/strict";
import { test } from "node:test";
import { Autosaver } from "../lib/autosave.ts";

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

function setup(save: (v: number) => Promise<number>) {
  const saved: number[] = [];
  const errors: unknown[] = [];
  const saver = new Autosaver<number, number>(save, (r) => saved.push(r), (e) => errors.push(e), 20);
  return { saver, saved, errors };
}

test("rapid edits are saved once, with the last value", async () => {
  const { saver, saved } = setup(async (v) => v);
  [1, 2, 3].forEach((v) => saver.schedule(v));
  await wait(50);
  assert.deepEqual(saved, [3]);
});

test("flush sends a pending edit immediately", async () => {
  const { saver, saved } = setup(async (v) => v);
  saver.schedule(7);
  await saver.flush();
  assert.deepEqual(saved, [7]);
});

test("a slow old save cannot land after a newer one", async () => {
  const { saver, saved } = setup(async (v) => (await wait(v === 1 ? 60 : 1), v));
  saver.schedule(1);
  await wait(30);
  saver.schedule(2);
  await saver.flush();
  assert.deepEqual(saved, [1, 2]);
});

test("a failed save is kept and retried by the next flush", async () => {
  let fail = true;
  const { saver, saved, errors } = setup(async (v) => {
    if (fail) throw new Error("offline");
    return v;
  });
  saver.schedule(5);
  await assert.rejects(saver.flush(), /offline/);
  assert.equal(errors.length, 1);
  fail = false;
  await saver.flush();
  assert.deepEqual(saved, [5]);
});

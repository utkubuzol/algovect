"use client";
import { Reveal } from "@/components/Reveal";

const LIMITS = [
  "Paper only. Algovect does not place orders in live accounts during the beta; paper fills do not model real market impact.",
  "Reconciliation assumes the account trades only through Algovect. Manual trades show up as mismatches, on purpose.",
  "Language models may draft a strategy or answer questions about your journal. They never place an order or change a risk limit.",
  "Nothing here is investment advice, a signal service, or a track record you can buy. You write the rules; the software enforces them.",
];

export function HonestLimits() {
  return (
    <section className="k-section" aria-labelledby="limits-h">
      <Reveal className="k-limits">
        <h3 className="k-h3" id="limits-h">What this is not.</h3>
        <ul>
          {LIMITS.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
        <p className="k-limits__note">
          Live figures are on your dashboard. This page shows a showcase paper
          account&rsquo;s journal when one is connected.
        </p>
      </Reveal>
    </section>
  );
}

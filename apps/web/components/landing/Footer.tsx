import { Logo } from "./Logo";
import { CONTACT_URL, CONTACT_EMAIL, MEMBERSHIP_URL } from "./styles";

export function Footer() {
  return (
    <footer className="k-footer" id="membership">
      <div className="k-brand">
        <Logo size={20} />
        <span className="k-wordmark">ALGOVECT</span>
      </div>
      <p className="k-footer__line">
        Algovect is in paper-trading beta. Members connect their own Alpaca paper
        account and get the dashboard, the risk engine with a kill switch, daily
        broker reconciliation, Telegram alerts and the full decision journal —
        every signal, every rejection, every fill. Request access below or write
        to <a href={CONTACT_URL}>{CONTACT_EMAIL}</a>.
      </p>
      <div className="k-footer__links">
        <a href={MEMBERSHIP_URL}>Get access</a>
        <a href={CONTACT_URL}>Contact us</a>
      </div>
      <p className="k-footer__line" style={{ opacity: 0.7 }}>
        Algovect is software, not an investment adviser or broker. Everything runs
        in simulated (paper) accounts. Nothing here is investment advice or a
        solicitation, and past simulated results do not imply future returns.
      </p>
    </footer>
  );
}

import { Link } from "react-router-dom";
import { useNavTabs } from "./Header";
// import { InstagramIcon, LinkedinIcon, YoutubeIcon } from "./Icons";

export function Footer() {
  const tabs = useNavTabs();
  return (
    <footer className="site-footer">
      <section className="newsletter" aria-labelledby="newsletter-title">
        <div className="wrap">
          <div>
            <h2 id="newsletter-title">New lines, monthly</h2>
            <p className="muted" style={{ marginTop: 8 }}>
              Goods-in, restocks and end-of-line stock, one email a month.
            </p>
          </div>
          <div>
            <form onSubmit={(e) => e.preventDefault()} aria-describedby="newsletter-note">
              <label htmlFor="newsletter-email" className="visually-hidden">Email address</label>
              <input id="newsletter-email" className="input" type="email" placeholder="Email address" disabled />
              <button type="submit" className="btn" disabled>Sign up</button>
            </form>
            <p id="newsletter-note" className="small muted" style={{ marginTop: 8 }}>
              Newsletter sign-up opens soon. Order emails are set in your account.
            </p>
          </div>
        </div>
      </section>
      <div className="footer-main">
        <div className="wrap">
          <div className="footer-cols">
            <nav aria-labelledby="f-help">
              <h2 id="f-help">Help</h2>
              <ul>
                <li><Link to="/track">Order status</Link></li>
                <li><Link to="/help#delivery">Delivery</Link></li>
                <li><Link to="/returns">Returns</Link></li>
                <li><Link to="/help#payment">Payment</Link></li>
                <li><Link to="/help">Contact us</Link></li>
              </ul>
            </nav>
            <nav aria-labelledby="f-shop">
              <h2 id="f-shop">Shop</h2>
              <ul>
                {tabs.map((s) => (
                  <li key={s.slug}><Link to={`/c/${s.slug}`}>{s.label}</Link></li>
                ))}
              </ul>
            </nav>
            <nav aria-labelledby="f-company">
              <h2 id="f-company">Company</h2>
              <ul>
                <li><Link to="/help#about">About BitStock</Link></li>
                <li><Link to="/help#warehouse">Our warehouse</Link></li>
                <li><Link to="/staff/inventory">Staff sign-in</Link></li>
              </ul>
            </nav>
            <nav aria-labelledby="f-business">
              <h2 id="f-business">For business</h2>
              <ul>
                <li><Link to="/register">Open an account</Link></li>
                <li><Link to="/help#bulk">Bulk and business quotes</Link></li>
                <li><Link to="/help#payment">Invoices and GST</Link></li>
              </ul>
            </nav>
            <div className="footer-contact">
              <h2 style={{ fontSize: 16, marginBottom: 16, textTransform: "none" }}>BitStock</h2>
              <p className="small muted">Warehouse and trade counter, Singapore.</p>
              <p className="small muted">Orders paid by 2pm ship the same working day.</p>
              {/* <div className="socials" style={{ marginTop: 16 }}>
                <a className="icon-btn" href="#" aria-label="BitStock on Instagram"><InstagramIcon size={20} /></a>
                <a className="icon-btn" href="#" aria-label="BitStock on YouTube"><YoutubeIcon size={20} /></a>
                <a className="icon-btn" href="#" aria-label="BitStock on LinkedIn"><LinkedinIcon size={20} /></a>
              </div> */}
            </div>
          </div>
          <div className="footer-base">
            <label className="region">
              <span className="visually-hidden">Region</span>
              <select className="select" defaultValue="SG" style={{ minHeight: 36, width: "auto", fontSize: 13 }}>
                <option value="SG">Singapore (S$)</option>
              </select>
            </label>
            <nav aria-label="Legal">
              <Link to="/help#terms">Terms of sale</Link>
              <Link to="/help#privacy">Privacy</Link>
              <Link to="/help#cookies">Cookies</Link>
              <Link to="/help#credits">Photo credits</Link>
            </nav>
            <p>© {new Date().getFullYear()} BitStock</p>
          </div>
        </div>
      </div>
    </footer>
  );
}

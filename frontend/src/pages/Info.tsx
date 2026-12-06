// Static help pages: delivery, returns, payment, and not found.
import { Link } from "react-router-dom";
import { PHOTO_CREDITS } from "../assets/images/credits";

export function Help() {
  return (
    <div className="wrap info">
      <h1>Help</h1>
      <div className="info-grid">
        <nav className="info-nav" aria-label="Help topics">
          <a href="#delivery">Delivery</a>
          <a href="#payment">Payment and GST</a>
          <a href="#bulk">Bulk and business quotes</a>
          <Link to="/returns">Returns</Link>
          <a href="#about">About us</a>
          <a href="#credits">Photo credits</a>
        </nav>
        <div className="info-body">
          <section id="delivery">
            <h2>Delivery</h2>
            <p>We deliver across Singapore. Choose the speed at checkout; the charge depends on parcel weight and shows before you pay.</p>
            <table className="spec-table" style={{ maxWidth: 560 }}>
              <tbody>
                <tr><th scope="row">Next day</th><td>Paid by 2pm on a working day</td></tr>
                <tr><th scope="row">Three day</th><td>Three working days</td></tr>
                <tr><th scope="row">One week</th><td>Five to seven working days</td></tr>
              </tbody>
            </table>
            <p className="muted small">Lithium batteries ship by road and are labelled UN3481. Fragile parts are double-boxed. Very heavy orders may not qualify for every speed.</p>
          </section>
          <section id="payment">
            <h2>Payment and GST</h2>
            <p>Prices are in Singapore dollars and exclude GST. GST at 9% is added to the parts and delivery at checkout and shown on your order.</p>
          </section>
          <section id="bulk">
            <h2>Bulk and business quotes</h2>
            <p>For school labs, office fit-outs or system builds, call the trade counter with the part numbers and quantities. We quote lead times from stock and from our suppliers.</p>
          </section>
          <section id="about">
            <h2>About us</h2>
            <p>BitStock is a computer parts and peripherals warehouse in Singapore, selling to PC builders, gamers, schools and businesses. Every part is tracked by batch or serial number from goods-in to despatch.</p>
          </section>
          <section id="credits">
            <h2>Photo credits</h2>
            <p className="small muted">Photos from Wikimedia Commons, Flickr and Pexels, resized, cropped or padded to fit. Where no licensed photo of the exact model exists, a similar product is shown.</p>
            <ul className="small credits">
              {PHOTO_CREDITS.map((c) => (
                <li key={c.used}>
                  {c.used}: <a href={c.source} className="text-link">photo</a> by {c.artist},{" "}
                  <a href={c.licenseUrl} className="text-link">{c.license}</a>
                  {c.note && <> ({c.note})</>}
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}

export function Returns() {
  return (
    <div className="wrap info narrow">
      <h1>Returns</h1>
      <p className="lead" style={{ marginTop: 24 }}>Return parts within 30 days of delivery.</p>
      <ol className="numbered">
        <li><span><strong>Request.</strong> Contact customer service with your order number and the lines to return.</span></li>
        <li><span><strong>Send.</strong> Pack the parts in their original box and packaging and send them back with the return number.</span></li>
        <li><span><strong>Inspect.</strong> We check each part on arrival. Parts fit for resale go back on the shelf.</span></li>
        <li><span><strong>Refund.</strong> We refund to the card you paid with. Large refunds need a manager's approval first.</span></li>
      </ol>
      <p className="muted small" style={{ marginTop: 24 }}>Cancel an order that has not shipped from <Link to="/account/orders" className="text-link">your orders</Link> instead; the refund is automatic.</p>
    </div>
  );
}

export function NotFoundPage() {
  return (
    <div className="wrap narrow" style={{ paddingTop: 64 }}>
      <p className="eyebrow">Error 404</p>
      <h1 style={{ marginTop: 8 }}>Page not found</h1>
      <p className="muted" style={{ margin: "16px 0 32px" }}>The link may be out of date. Search for a part, or start from the home page.</p>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <Link to="/" className="btn">Go to home page</Link>
        <Link to="/search" className="btn btn-outline">Browse parts</Link>
      </div>
    </div>
  );
}

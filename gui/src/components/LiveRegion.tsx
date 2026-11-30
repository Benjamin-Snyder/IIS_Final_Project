// Announces connection changes to screen readers (politely, without
// stealing focus). Toasts announce themselves (role="status"/"alert").

import type { ConnectionView } from "../lib/connection";

export function LiveRegion({ view }: { view: ConnectionView }) {
  return (
    <div className="sr-only" aria-live="polite" aria-atomic="true">
      {`Grid ${view.label.toLowerCase()}${view.detail ? `, ${view.detail}` : ""}.`}
    </div>
  );
}

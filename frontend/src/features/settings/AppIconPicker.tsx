import { useState } from 'react';
import { APP_ICONS, DEFAULT_APP_ICON, appIconLink, appIconSrc, applyAppIcon, getAppIcon } from '../../lib/appIcon';
import { isStandalone } from '../../lib/pwa';

/**
 * Home Screen icon colour. The colours come from src/data/appIcons.json, which
 * mirrors the primary colours (ACCENTS in lib/theme.ts).
 */
export function AppIconPicker() {
  const [icon, setIcon] = useState(getAppIcon);
  const [changed, setChanged] = useState(false);
  const [copied, setCopied] = useState<string | null>(null);
  const installed = isStandalone();

  const copyLink = async () => {
    const link = appIconLink(icon);
    try {
      await navigator.clipboard.writeText(link);
      setCopied('Copied. Paste it into Safari.');
    } catch {
      setCopied(link);
    }
  };

  return (
    <>
      <div className="icon-pick" role="radiogroup" aria-label="Home Screen icon">
        {APP_ICONS.map((o) => (
          <button
            key={o.id}
            role="radio"
            aria-checked={icon === o.id}
            aria-label={o.id === DEFAULT_APP_ICON ? `${o.name} (default)` : o.name}
            title={o.name}
            onClick={() => {
              applyAppIcon(o.id);
              setIcon(o.id);
              setChanged(true);
              setCopied(null);
            }}
          >
            <img src={appIconSrc(o.id)} alt="" />
          </button>
        ))}
      </div>
      {installed ? (
        <div className="note">
          {changed && <p><strong>Saved.</strong> Your Home Screen keeps the old icon until you add the app again:</p>}
          {!changed && <p>iPad and iPhone set the icon when the app is added. To change it:</p>}
          <ol>
            <li>Copy the link below and open it in Safari.</li>
            <li>Tap Share, then <b>Add to Home Screen</b>.</li>
            <li>Press and hold the old icon and remove it.</li>
          </ol>
          <button onClick={copyLink}>Copy link with this icon</button>
          {copied && <p className="copied" aria-live="polite">{copied}</p>}
        </div>
      ) : (
        <p className="note">
          Used when you add Household to your Home Screen (Share, then <b>Add to Home Screen</b>). Already added it? Remove the old icon and add it again.
        </p>
      )}
    </>
  );
}

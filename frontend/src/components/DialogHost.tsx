import { useEffect, useState } from 'react';
import { CategoryDialog } from '../features/budget/CategoryDialog';
import { ImportDialog } from '../features/budget/ImportDialog';
import { DayDialog } from '../features/calendar/DayDialog';
import { ItemDialog } from '../features/calendar/ItemDialog';
import { ItemForm } from '../features/calendar/ItemForm';
import { SettingsDialog } from '../features/settings/SettingsDialog';
import { UploadDialog } from '../features/upload/UploadDialog';
import { useHousehold } from '../state/household';
import { useUi } from '../state/ui';
import { Modal } from './Modal';

/** Renders whichever pop-up is open. */
export function DialogHost() {
  const { dialog, setDialog, formDirty } = useUi();
  const { items } = useHousehold();
  const [confirming, setConfirming] = useState(false);
  const key = JSON.stringify(dialog);
  useEffect(() => setConfirming(false), [key]);
  if (!dialog) return null;

  // A form with unsaved typing asks before a backdrop tap or Escape throws it away.
  const close = () => (formDirty.current ? setConfirming(true) : setDialog(null));

  let body;
  switch (dialog.kind) {
    case 'item':
      body = <ItemDialog id={dialog.id} />;
      break;
    case 'day':
      body = <DayDialog date={dialog.date} />;
      break;
    case 'form':
      body = <ItemForm key={key} item={items.find((i) => i.id === dialog.id)} date={dialog.date} type={dialog.type} />;
      break;
    case 'upload':
      body = <UploadDialog />;
      break;
    case 'import':
      body = <ImportDialog />;
      break;
    case 'category':
      body = <CategoryDialog name={dialog.name} />;
      break;
    case 'settings':
      body = <SettingsDialog at={dialog.at} />;
      break;
  }
  return (
    <Modal onClose={close} contentKey={key}>
      {confirming && (
        <div className="discard" role="alert">
          <p>Discard what you've typed?</p>
          <div className="row" style={{ margin: 0 }}>
            <button className="pri" autoFocus onClick={() => setConfirming(false)}>Keep editing</button>
            <button
              className="danger"
              onClick={() => {
                formDirty.current = false;
                setDialog(null);
              }}
            >
              Discard
            </button>
          </div>
        </div>
      )}
      {body}
    </Modal>
  );
}

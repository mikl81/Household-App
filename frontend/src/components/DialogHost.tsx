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
  const { dialog, setDialog } = useUi();
  const { items } = useHousehold();
  if (!dialog) return null;
  const close = () => setDialog(null);
  const key = JSON.stringify(dialog);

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
    case 'settings':
      body = <SettingsDialog />;
      break;
  }
  return (
    <Modal onClose={close} contentKey={key}>
      {body}
    </Modal>
  );
}

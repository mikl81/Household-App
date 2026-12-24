import { useId, useState, type InputHTMLAttributes } from 'react';

interface FieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'onChange'> {
  label: string;
  error?: string;
  password?: boolean;
  onChange: (value: string) => void;
}

/** A labelled input with its error below; a password can be shown. */
export function Field({ label, error, password, onChange, id, ...input }: FieldProps) {
  const [shown, setShown] = useState(false);
  const errId = useId();
  const box = (
    <input id={id} type={password && !shown ? 'password' : 'text'} onChange={(e) => onChange(e.target.value)} aria-invalid={!!error} aria-describedby={errId} {...input} />
  );
  return (
    <div>
      <label htmlFor={id}>{label}</label>
      {password ? (
        <div className="pw">
          {box}
          <button type="button" className="ghost" aria-label={shown ? 'Hide password' : 'Show password'} onClick={() => setShown(!shown)}>
            {shown ? 'Hide' : 'Show'}
          </button>
        </div>
      ) : (
        box
      )}
      <p className="err" id={errId} role="alert">{error}</p>
    </div>
  );
}

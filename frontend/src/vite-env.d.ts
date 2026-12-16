/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** VAPID public key from the backend, for web push. */
  readonly VITE_VAPID_PUBLIC_KEY?: string;
}

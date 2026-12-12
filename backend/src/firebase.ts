import admin from 'firebase-admin';
import { config } from './config';

// In memory (test) mode Firebase is never initialised and the store uses services/memoryStore.ts.
if (config.storeBackend !== 'memory') {
  admin.initializeApp({
    credential: admin.credential.applicationDefault(),
    projectId: config.firebase.projectId,
  });
}

export const db = (config.storeBackend === 'memory'
  ? undefined
  : admin.firestore()) as unknown as admin.firestore.Firestore;

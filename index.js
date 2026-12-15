import path from 'node:path';
import { fileURLToPath } from 'node:url';

const studioRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), 'studio');

/**
 * Host half of the UE Studio bundle.
 *
 * It registers one shell-environment fact, so studio helper scripts can locate
 * the bundled runtime from any session. It opens no network connection and
 * registers no tool. The context half lives in ./context.js and is mounted by
 * the studio presets.
 */
export const inject = ['shellEnv'];

export function apply(ctx) {
  const root = studioRoot.replaceAll('\\', '/');
  ctx.shellEnv.register({
    name: 'ue-studio-runtime-root',
    variables: {
      DSH_UE_STUDIO_ROOT: {
        description: 'Absolute path to the UE Studio runtime bundled with this plugin.',
      },
    },
    resolve: () => ({ DSH_UE_STUDIO_ROOT: root }),
  });
}

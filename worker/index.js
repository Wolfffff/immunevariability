import { Container, getContainer } from '@cloudflare/containers';

// Runs the Dockerfile in this repo (shiny run on port 7860).
export class ShinyApp extends Container {
  defaultPort = 7860;
  // Stop the container after 15 idle minutes; it cold-starts on the next visit.
  sleepAfter = '15m';
}

export default {
  async fetch(request, env) {
    // One shared instance: a Shiny session is a websocket tied to one process.
    return getContainer(env.SHINY_APP).fetch(request);
  },
};

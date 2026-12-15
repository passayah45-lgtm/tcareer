// A single loopback origin for Chrome cookies, Next.js and the isolated Django API.
import {localOrigin} from "../../frontend/tests/local-origin.mjs";
await localOrigin("http://127.0.0.1:3443", "http://127.0.0.1:8143", false, 3442);

import {localOrigin} from "../../frontend/tests/local-origin.mjs";
const phase2 = process.env.TCAREER_PHASE2_PREVIEW === "1";
const independent = process.env.TCAREER_INDEPENDENT_REVIEW_QA === "1";
const workspace=independent && process.env.TCAREER_REVIEW_WORKSPACE==="1";
const catalogue=workspace && process.env.TCAREER_CATALOGUE_QA==="1";
await localOrigin("http://127.0.0.1:" + (catalogue?3529:workspace?3527:independent ? 3525 : phase2 ? 3523 : 3521), "http://127.0.0.1:" + (catalogue?8263:workspace?8262:independent ? 8261 : phase2 ? 8260 : 8259), false, workspace?3526:independent ? 3524 : phase2 ? 3522 : 3520);

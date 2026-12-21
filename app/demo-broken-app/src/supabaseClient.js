// Check&Ship demo app: browser code, BROKEN ON PURPOSE. All keys are FAKE.
import { createClient } from "@supabase/supabase-js";

const SUPABASE_URL = "https://demo-project.supabase.co";

// HOLE 7: a secret key in browser code. Anyone can open DevTools and copy it.
// This one is fake (made for the demo), but the format is real.
const SUPABASE_KEY = "sb_secret_FAKEdemoKEYforCheckAndShip000";

export const supabase = createClient(SUPABASE_URL, SUPABASE_KEY);

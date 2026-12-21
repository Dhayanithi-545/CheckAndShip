// Check&Ship demo app: Stripe webhook, BROKEN ON PURPOSE.
// HOLE 9: the Stripe signature is never checked, so anyone can send a fake
// "payment succeeded" event and get paid features for free.
import { createClient } from "npm:@supabase/supabase-js";

const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SECRET_KEY")!);

Deno.serve(async (req) => {
  const event = await req.json();
  if (event.type === "checkout.session.completed") {
    await db.from("profiles").update({ full_name: "PAID" }).eq("id", event.data.object.client_reference_id);
  }
  return new Response("ok");
});

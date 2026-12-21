// Check&Ship demo app: AI chat edge function, BROKEN ON PURPOSE.
// HOLE 8: no login check and no spending cap. Anyone can call it in a loop
// and run up the OpenAI bill.
Deno.serve(async (req) => {
  const { prompt } = await req.json();
  const res = await fetch("https://api.openai.com/v1/chat/completions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${Deno.env.get("OPENAI_API_KEY")}`,
    },
    body: JSON.stringify({ model: "gpt-4o-mini", messages: [{ role: "user", content: prompt }] }),
  });
  return new Response(await res.text(), { headers: { "Content-Type": "application/json" } });
});

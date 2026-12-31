self.addEventListener("push", (event) => {
  let data = { title: "FX Monitor", body: "Rate alert triggered." };
  try {
    if (event.data) data = { ...data, ...event.data.json() };
  } catch (e) {
    if (event.data) data.body = event.data.text() || data.body;
  }
  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
    })
  );
});

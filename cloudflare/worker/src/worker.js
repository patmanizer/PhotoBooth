export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;

    const json = (data, status = 200) =>
      Response.json(data, {
        status,
        headers: { "Cache-Control": "no-store" }
      });

    // Authenticate Raspberry Pi requests
    function authorized() {
      return request.headers.get("Authorization") ===
        `Bearer ${env.API_SECRET}`;
    }

    // Register new photo
    if (path === "/api/register" && request.method === "POST") {
      if (!authorized()) return json({ error: "Unauthorized" }, 401);

      try {
        const { id } = await request.json();

        if (!id || !/^[a-zA-Z0-9_-]{6,64}$/.test(id)) {
          return json({ error: "Invalid photo ID" }, 400);
        }

        await env.PHOTOS.put(id, JSON.stringify({
          status: "uploading",
          dropbox_url: null,
          accessed: false,
          created_at: new Date().toISOString()
        }), {
          expirationTtl: 2592000
        });

        return json({ success: true, id });
      } catch {
        return json({ error: "Invalid request" }, 400);
      }
    }

    // Mark photo as ready
    if (path === "/api/ready" && request.method === "POST") {
      if (!authorized()) return json({ error: "Unauthorized" }, 401);

      try {
        const { id, dropbox_url } = await request.json();

        if (!id || !dropbox_url) {
          return json({ error: "Missing information" }, 400);
        }

        const parsed = new URL(dropbox_url);

        if (!["www.dropbox.com", "dropbox.com",
              "dl.dropboxusercontent.com"].includes(parsed.hostname)) {
          return json({ error: "Invalid Dropbox URL" }, 400);
        }

        const existing = await env.PHOTOS.get(id, { type: "json" });

        if (!existing) {
          return json({ error: "Photo not registered" }, 404);
        }

        await env.PHOTOS.put(id, JSON.stringify({
          ...existing,
          status: "ready",
          dropbox_url
        }), {
          expirationTtl: 2592000
        });

        return json({ success: true });
      } catch {
        return json({ error: "Invalid request" }, 400);
      }
    }

    // Check photo status
    if (path.startsWith("/api/status/")) {
      const id = path.split("/").pop();

      const photo = await env.PHOTOS.get(id, { type: "json" });

      if (!photo) return json({ error: "Not found" }, 404);

      const accessed = await env.PHOTOS.get(`${id}:accessed`);
      return json({
        ...photo,
        accessed: photo.accessed === true || accessed === "true"
      });
    }

    // Permanent QR code landing URL
    if (path.startsWith("/p/")) {
      const id = path.split("/").pop();

      if (!/^[a-zA-Z0-9_-]{6,64}$/.test(id)) {
        return new Response("Invalid photo ID", { status: 400 });
      }

      const photo = await env.PHOTOS.get(id, { type: "json" });

      if (!photo) {
        return new Response("Photo not found", { status: 404 });
      }

      if (request.method === "GET") {
        try {
          const accessed = await env.PHOTOS.get(`${id}:accessed`);
          if (accessed !== "true") {
            await env.PHOTOS.put(`${id}:accessed`, "true", {
              expirationTtl: 2592000
            });
          }
        } catch (error) {
          console.error(`Failed to record photo access for ${id}:`, error);
        }
      }

      if (photo.status === "ready") {
        return Response.redirect(photo.dropbox_url, 302);
      }

      return new Response(`
        <!DOCTYPE html>
        <html>
        <head>
          <meta name="viewport" content="width=device-width, initial-scale=1">
          <title>PhotoBooth - Preparing Your Photo</title>
          <style>
            body {
              font-family: Arial, sans-serif;
              background: #f5f5f5;
              display: flex;
              justify-content: center;
              align-items: center;
              min-height: 90vh;
              text-align: center;
              margin: 0;
            }
            .card {
              background: white;
              padding: 40px 25px;
              border-radius: 18px;
              max-width: 400px;
              box-shadow: 0 4px 20px rgba(0,0,0,.08);
            }
            h1 { color: #222; }
            p { color: #666; line-height: 1.6; }
            .loader {
              border: 5px solid #eee;
              border-top: 5px solid #333;
              border-radius: 50%;
              width: 40px;
              height: 40px;
              animation: spin 1s linear infinite;
              margin: 25px auto;
            }
            @keyframes spin {
              to { transform: rotate(360deg); }
            }
          </style>
        </head>
        <body>
          <div class="card">
            <h1>📸 Your Photo Is Being Prepared!</h1>
            <div class="loader"></div>
            <p>Your photo is currently uploading.</p>
            <p>Please wait a few moments.</p>
            <p id="status">Checking photo availability...</p>
          </div>

          <script>
            async function checkPhoto() {
              try {
                const response = await fetch(
                  "/api/status/${id}",
                  { cache: "no-store" }
                );

                if (response.ok) {
                  const photo = await response.json();

                  if (photo.status === "ready") {
                    document.getElementById("status").innerText =
                      "Your photo is ready! Redirecting...";

                    window.location.replace("/p/${id}");
                    return;
                  }
                }
              } catch (error) {
                console.log("Waiting for photo...");
              }

              setTimeout(checkPhoto, 3000);
            }

            setTimeout(checkPhoto, 3000);
          </script>
        </body>
        </html>
      `, {
        headers: {
          "Content-Type": "text/html;charset=UTF-8",
          "Cache-Control": "no-store"
        }
      });
    }

    return json({
      service: "PhotoBooth",
      status: "online"
    });
  }
};
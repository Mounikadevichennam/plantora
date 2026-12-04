async function translateDisplayedResult(targetLang) {
      const loader = document.getElementById("loader");
      loader.style.display = "flex";
      try {
        const res = await fetch("/translate-result", {
          method: "POST",
          headers: { "Content-Type": "application/json", ...getRequestHeaders() },
          body: JSON.stringify({ target_language: targetLang, result_data: lastResultData })
        });
        if (res.ok) {
          const translatedData = await res.json();
          renderResultCard(translatedData);
        }
      } catch (err) {
        // Keep existing card if offline
      } finally {
        loader.style.display = "none";
      }
    }
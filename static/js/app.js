// NEWAME Bazaar client enhancements (PWA registration, image gallery switcher, share & install prompt)
document.addEventListener("DOMContentLoaded", () => {
  // Register Service Worker for PWA installability
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  // PWA Install Prompt banner handling
  let deferredPrompt = null;
  const installBtn = document.getElementById("nb-pwa-install-btn");
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredPrompt = e;
    if (installBtn) {
      installBtn.classList.remove("d-none");
      installBtn.addEventListener("click", async () => {
        if (!deferredPrompt) return;
        deferredPrompt.prompt();
        await deferredPrompt.userChoice;
        deferredPrompt = null;
        installBtn.classList.add("d-none");
      });
    }
  });

  // Product detail image gallery switcher
  const mainImg = document.getElementById("nb-main-product-image");
  const thumbs = document.querySelectorAll(".nb-gallery-thumb");
  if (mainImg && thumbs.length) {
    thumbs.forEach((thumb) => {
      thumb.addEventListener("click", () => {
        mainImg.src = thumb.dataset.full || thumb.src;
        thumbs.forEach((t) => t.classList.remove("active"));
        thumb.classList.add("active");
      });
    });
  }

  // Copy link button
  const copyBtns = document.querySelectorAll("[data-copy-url]");
  copyBtns.forEach((btn) => {
    btn.addEventListener("click", async () => {
      const url = btn.getAttribute("data-copy-url");
      try {
        await navigator.clipboard.writeText(url);
        const orig = btn.innerHTML;
        btn.innerHTML = '<i class="bi bi-check2"></i> Link Copied';
        setTimeout(() => (btn.innerHTML = orig), 2000);
      } catch {
        window.prompt("Copy this product link:", url);
      }
    });
  });

  // Native Web Share button if supported
  const nativeShareBtn = document.getElementById("nb-native-share-btn");
  if (nativeShareBtn && navigator.share) {
    nativeShareBtn.classList.remove("d-none");
    nativeShareBtn.addEventListener("click", async () => {
      try {
        await navigator.share({
          title: nativeShareBtn.dataset.title,
          text: nativeShareBtn.dataset.text,
          url: nativeShareBtn.dataset.url,
        });
      } catch {
        // user dismissed
      }
    });
  }
});

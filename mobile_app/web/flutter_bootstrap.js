{{flutter_js}}
{{flutter_build_config}}

// Every file from this server, and from the folder of this very build
// (web/index.html). Flutter's own version of this file would fetch the letters
// it misses from Google, and register a service worker: that is retired, and the
// app keeps nothing for use without internet.
{
  const files = document.documentElement.dataset.files;
  _flutter.loader.load({
    config: {
      fontFallbackBaseUrl: `${files}no-letters/`,
      ...(files && { entrypointBaseUrl: files, assetBase: files, canvasKitBaseUrl: `${files}canvaskit/` }),
    },
  });
}

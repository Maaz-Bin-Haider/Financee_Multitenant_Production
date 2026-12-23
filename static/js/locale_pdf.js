/* jsPDF's built-in fonts cannot shape Arabic/Indic text. Draw those text runs
   with the browser's shaping engine; keep ordinary numbers/Latin text native.
   Non-Latin runs are embedded as transparent images, so they remain legible
   without depending on fonts installed on the PDF reader's device. With
   everyCharacter, so is any other text those fonts have no letters for, such as
   a symbol typed in a note, and the caller marks what reads from right to left. */
(function (root) {
  'use strict';
  function attach(doc, everyCharacter) {
    if (doc.financeeUnicodeText || !root.document) return doc;
    doc.financeeUnicodeText = true;
    var originalText = doc.text, originalWidth = doc.getTextWidth;
    var originalUnits = doc.getStringUnitWidth, originalSplit = doc.splitTextToSize;
    // What the built-in fonts print: Latin letters and the signs of the Windows Latin set.
    var printed = /[^\x00-\xff\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013\u2014\u2018-\u201a\u201c-\u201e\u2020-\u2022\u2026\u2030\u2039\u203a\u20ac\u2122]/;
    function unicode(text) {
      return (everyCharacter ? printed : /[\u0600-\u08ff\u0900-\u097f\ufb50-\ufdff\ufe70-\ufeff]/).test(String(text));
    }
    function measure(text, size) {
      var canvas = document.createElement('canvas'), ctx = canvas.getContext('2d');
      var font = doc.getFont(), style = font.fontStyle || 'normal';
      var pixels = size * 4 / 3;
      ctx.font = (style.indexOf('italic') >= 0 ? 'italic ' : '') +
        (style.indexOf('bold') >= 0 ? 'bold ' : '') + pixels + 'px Tahoma, Arial, sans-serif';
      ctx.direction = document.documentElement.dir === 'rtl' && !everyCharacter ? 'rtl' : 'ltr';
      return {canvas: canvas, ctx: ctx, pixels: pixels, metrics: ctx.measureText(String(text))};
    }
    function width(text, size) { return measure(text, size).metrics.width * .75 / doc.internal.scaleFactor; }
    doc.getTextWidth = function (text) {
      return unicode(text) ? width(text, doc.getFontSize()) : originalWidth.apply(doc, arguments);
    };
    doc.getStringUnitWidth = function (text, options) {
      if (!unicode(text)) return originalUnits.apply(doc, arguments);
      var size = options && options.fontSize || doc.getFontSize();
      return width(text, size) * doc.internal.scaleFactor / size;
    };
    doc.splitTextToSize = function (text, maximum, options) {
      if (!unicode(text) || typeof text !== 'string') return originalSplit.apply(doc, arguments);
      var lines = [], size = options && options.fontSize || doc.getFontSize();
      text.split('\n').forEach(function (paragraph) {
        var line = '';
        paragraph.split(/\s+/).forEach(function (word) {
          var next = line ? line + ' ' + word : word;
          if (line && width(next, size) > maximum) { lines.push(line); line = ''; }
          // Long identifiers remain printable inside narrow table columns.
          if (width(word, size) > maximum) {
            Array.from(word).forEach(function (letter) {
              if (line && width(line + letter, size) > maximum) { lines.push(line); line = ''; }
              line += letter;
            });
          } else line = line ? line + ' ' + word : word;
        });
        lines.push(line);
      });
      return lines;
    };
    doc.text = function (text, x, y, options) {
      if (!unicode(text) || typeof x !== 'number' || typeof y !== 'number') return originalText.apply(doc, arguments);
      options = options && typeof options === 'object' ? options : {};
      var lines = Array.isArray(text) ? text : String(text).split('\n');
      if (options.maxWidth && !Array.isArray(text)) lines = doc.splitTextToSize(String(text), options.maxWidth);
      var size = doc.getFontSize(), scale = doc.internal.scaleFactor;
      lines.forEach(function (line, index) {
        if (!line) return;
        var m = measure(line, size), pad = m.pixels, factor = 2;
        var textWidth = m.metrics.width;
        var font = m.ctx.font, direction = m.ctx.direction;
        m.canvas.width = Math.ceil((textWidth + pad * 2) * factor);
        m.canvas.height = Math.ceil(m.pixels * 3 * factor);
        // Resizing resets canvas state.
        m.ctx.scale(factor, factor); m.ctx.font = font; m.ctx.direction = direction;
        m.ctx.textAlign = 'left'; m.ctx.textBaseline = 'alphabetic';
        m.ctx.fillStyle = doc.getTextColor();
        m.ctx.fillText(String(line), pad, pad * 2);
        var unit = .75 / scale, left = x;
        if (options.align === 'right') left -= textWidth * unit;
        if (options.align === 'center') left -= textWidth * unit / 2;
        var baseline = y + index * size * doc.getLineHeightFactor() / scale;
        doc.addImage(m.canvas.toDataURL('image/png'), 'PNG', left - pad * unit,
          baseline - pad * 2 * unit, m.canvas.width / factor * unit,
          m.canvas.height / factor * unit, undefined, 'FAST');
      });
      return doc;
    };
    return doc;
  }
  root.FinanceePdfText = {attach: attach};
})(typeof window !== 'undefined' ? window : globalThis);

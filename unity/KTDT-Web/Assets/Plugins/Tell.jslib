mergeInto(LibraryManager.library, {
  KtdtTell: function (text) {
    if (window.ktdtTell) window.ktdtTell(UTF8ToString(text));
  }
});

import { EditorState, StateEffect, StateField, Compartment } from "@codemirror/state";
import { EditorView, keymap, lineNumbers, highlightActiveLineGutter, highlightActiveLine, drawSelection, dropCursor, rectangularSelection, Decoration } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { python } from "@codemirror/lang-python";
import { bracketMatching, indentOnInput, foldGutter, foldKeymap, syntaxHighlighting, defaultHighlightStyle } from "@codemirror/language";
import { closeBrackets, closeBracketsKeymap, autocompletion, completionKeymap } from "@codemirror/autocomplete";
import { searchKeymap, highlightSelectionMatches } from "@codemirror/search";

const markError = StateEffect.define();
const clearError = StateEffect.define();
const errorLines = StateField.define({
  create: () => Decoration.none,
  update(value, transaction) {
    value = value.map(transaction.changes);
    if (transaction.docChanged) value = Decoration.none;
    for (const effect of transaction.effects) {
      if (effect.is(clearError)) value = Decoration.none;
      if (effect.is(markError)) {
        const line = transaction.state.doc.line(Math.max(1, Math.min(effect.value, transaction.state.doc.lines)));
        value = Decoration.set([Decoration.line({ class: "cm-error-line" }).range(line.from)]);
      }
    }
    return value;
  },
  provide: field => EditorView.decorations.from(field),
});

export function mountEditor(parent, { code = "", onChange = () => {}, onRun = () => {} } = {}) {
  let silent = false;
  const editable = new Compartment();
  const view = new EditorView({
    parent,
    state: EditorState.create({
      doc: code,
      extensions: [
        editable.of([EditorState.readOnly.of(false), EditorView.editable.of(true)]),
        lineNumbers(), highlightActiveLineGutter(), foldGutter(), history(), drawSelection(),
        dropCursor(), rectangularSelection(), highlightActiveLine(), highlightSelectionMatches(),
        indentOnInput(), bracketMatching(), closeBrackets(), autocompletion(),
        python(), syntaxHighlighting(defaultHighlightStyle, { fallback: true }), errorLines,
        EditorView.lineWrapping,
        EditorView.contentAttributes.of({ "aria-label": "Python bot code", spellcheck: "false", autocapitalize: "off", autocorrect: "off" }),
        keymap.of([{ key: "Mod-Enter", run: () => { onRun(); return true; } }, indentWithTab,
          ...closeBracketsKeymap, ...defaultKeymap, ...historyKeymap, ...searchKeymap, ...foldKeymap, ...completionKeymap]),
        EditorView.updateListener.of(update => { if (update.docChanged && !silent) onChange(update.state.doc.toString()); }),
        EditorView.theme({
          "&": { height: "100%", fontSize: "13px", backgroundColor: "#fff", color: "#202936" },
          ".cm-scroller": { overflow: "auto", fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace", lineHeight: "1.8" },
          ".cm-content": { padding: "16px 0", caretColor: "#175d9c" },
          ".cm-line": { padding: "0 18px 0 10px" },
          ".cm-gutters": { backgroundColor: "#f7f9fb", color: "#8894a2", borderRight: "1px solid #e7ebf0" },
          ".cm-activeLineGutter": { backgroundColor: "#eaf1f8", color: "#315678" },
          ".cm-activeLine": { backgroundColor: "#f2f7fc" },
          "&.cm-focused": { outline: "none" },
          "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": { backgroundColor: "#cde1f6" },
          ".cm-cursor": { borderLeftColor: "#175d9c" },
          ".cm-foldGutter": { width: "12px" },
          ".cm-error-line": { backgroundColor: "#fff0f0", boxShadow: "inset 3px 0 #c44141" },
          ".cm-tooltip": { border: "1px solid #d5dce5", backgroundColor: "#fff", color: "#202936" },
        }),
      ],
    }),
  });
  return {
    getCode: () => view.state.doc.toString(),
    setCode(code) {
      silent = true;
      view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: code }, effects: clearError.of(null) });
      silent = false;
    },
    focus: () => view.focus(),
    setEditable(value) { view.dispatch({ effects: editable.reconfigure([EditorState.readOnly.of(!value), EditorView.editable.of(value)]) }); },
    markError(line) {
      if (Number.isInteger(line) && line > 0 && line <= view.state.doc.lines) {
        view.dispatch({ effects: [markError.of(line), EditorView.scrollIntoView(view.state.doc.line(line).from, { y: "center" })] });
      }
    },
    clearError: () => view.dispatch({ effects: clearError.of(null) }),
    destroy: () => view.destroy(),
  };
}

-- Layout rules: line breaking, code blocks and heading placement.
local LONG_WORD = 25

-- Lines that must remain on the page for a heading to start there.
local HEADING_SPACE = { 7, 6, 5 }

local ESCAPES = {
  ["\\"] = "\\textbackslash{}",
  ["{"] = "\\{",
  ["}"] = "\\}",
  ["$"] = "\\$",
  ["&"] = "\\&",
  ["#"] = "\\#",
  ["%"] = "\\%",
  ["_"] = "\\_",
  ["^"] = "\\textasciicircum{}",
  ["~"] = "\\textasciitilde{}",
  ["'"] = "\\textquotesingle{}",
  ['"'] = "\\textquotedbl{}",
  ["`"] = "\\textasciigrave{}",
  ["-"] = "{-}",
  [" "] = "\\ ",
}

local function chars(text)
  local list = {}
  for _, code in utf8.codes(text) do
    list[#list + 1] = utf8.char(code)
  end
  return list
end

-- Break only between ASCII characters, so combining marks stay intact.
local function can_break(a, b)
  return b ~= nil and #a == 1 and #b == 1
end

local function code(el, underline)
  local list = chars(el.text)
  local out = {}
  for i, c in ipairs(list) do
    out[#out + 1] = ESCAPES[c] or c
    if can_break(c, list[i + 1]) then
      out[#out + 1] = "\\allowbreak{}"
    end
  end
  local body = table.concat(out)
  if underline then
    body = "\\uline{" .. body .. "}"
  end
  return pandoc.RawInline("latex", "\\texttt{" .. body .. "}")
end

local function word(el)
  local list = chars(el.text)
  if #list <= LONG_WORD then
    return nil
  end

  local out = pandoc.List()
  local piece = ""
  for i, c in ipairs(list) do
    piece = piece .. c
    if can_break(c, list[i + 1]) then
      out:insert(pandoc.Str(piece))
      out:insert(pandoc.RawInline("latex", "\\allowbreak{}"))
      piece = ""
    end
  end
  out:insert(pandoc.Str(piece))
  return out
end

-- ulem cannot break inside a nested command such as \textbf{...}, so the
-- underline goes inside formatting and code, never around them.
local TEXT = { Str = true, Space = true, SoftBreak = true }
local NESTED = {
  Emph = true,
  Strong = true,
  Underline = true,
  SmallCaps = true,
  Superscript = true,
  Subscript = true,
  Quoted = true,
  Span = true,
}

local function underline(inlines)
  local out = pandoc.List()
  local open = false

  local function toggle(wanted)
    if wanted ~= open then
      out:insert(pandoc.RawInline("latex", wanted and "\\uline{" or "}"))
      open = wanted
    end
  end

  for _, el in ipairs(inlines) do
    toggle(TEXT[el.t] == true)
    if el.t == "Code" and not el.classes:includes("keep") then
      out:insert(code(el, true))
    else
      if el.t == "Code" then
        out:extend({
          pandoc.RawInline("latex", "\\uline{"),
          el,
          pandoc.RawInline("latex", "}"),
        })
      else
        if NESTED[el.t] then
          el.content = underline(el.content)
        end
        out:insert(el)
      end
    end
  end

  toggle(false)
  return out
end

-- Dropping the "uri" class makes bare URLs ordinary text, so they wrap
-- like long words and can be underlined.
local function link(el)
  el.classes = el.classes:filter(function(c)
    return c ~= "uri"
  end)
  if not el.classes:includes("struck") then
    el.content = underline(el.content)
  end
  return el
end

-- soul's \st (strikethrough) fails around links and drops characters from
-- inline code, so strike text with ulem's \sout instead.
local function struck(inlines)
  local out = pandoc.List()
  local open = false

  local function toggle(wanted)
    if wanted ~= open then
      out:insert(pandoc.RawInline("latex", wanted and "\\sout{" or "}"))
      open = wanted
    end
  end

  for _, el in ipairs(inlines) do
    toggle(TEXT[el.t] == true)
    if el.t == "Link" then
      el.classes:insert("struck")
    end
    if el.t == "Link" or NESTED[el.t] then
      el.content = struck(el.content)
      out:insert(el)
    elseif TEXT[el.t] then
      out:insert(el)
    else
      out:extend({
        pandoc.RawInline("latex", "\\sout{"),
        el,
        pandoc.RawInline("latex", "}"),
      })
    end
  end

  toggle(false)
  return out
end

local function strikeout(el)
  return struck(el.content)
end

-- PDF bookmarks drop raw LaTeX, so short code in headings stays native.
local function heading_code(el)
  return el:walk({
    Code = function(c)
      if #c.text <= LONG_WORD then
        c.classes:insert("keep")
        return c
      end
    end,
  })
end

-- Blocks with no language, or an unknown one, would render as plain verbatim,
-- which cannot wrap. Mark them "default" so they render like other code.
local function code_block(el)
  local latex = pandoc.write(pandoc.Pandoc({ el }), "latex", PANDOC_WRITER_OPTIONS)
  if latex:find("\\begin{Shaded}") then
    return nil
  end
  el.classes = pandoc.List({ "default" })
  return el
end

local function header(el)
  local lines = HEADING_SPACE[el.level]
  if lines then
    local space = "\\Needspace{" .. lines .. "\\baselineskip}"
    return { pandoc.RawBlock("latex", space), el }
  end
end

return {
  { Strikeout = strikeout },
  {
    traverse = "topdown",
    Header = heading_code,
    Link = link,
    Code = function(el)
      if not el.classes:includes("keep") then
        return code(el)
      end
    end,
    Str = word,
  },
  {
    CodeBlock = code_block,
    Header = header,
  },
}

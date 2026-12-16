-- Reviewer comments: instead of pandoc's HTML spans
--   <span class="comment-start" ...>text</span>anchor<span class="comment-end"></span>
-- insert a readable note after the anchor: anchor [💬 Author, 2026-02-18: text]

local comments = {}
local seq = 0

-- ASCII whitespace only: Lua's %s treats byte 0xA0 as a space and breaks UTF-8 (Р = D0 A0)
local function one_line(s)
  return (s:gsub("[ \t\r\n]+", " "):gsub("^ ", ""):gsub(" $", ""))
end

local function comment_id(el)
  return el.attributes["comment-id"] or el.attributes["id"]
end

local function is_end(el)
  return el.t == "Span" and el.classes:includes("comment-end")
end

local function render(c)
  local who = c.author
  if c.date ~= "" then
    who = who .. ", " .. c.date
  end
  -- raw html: both gfm and HTML tables output it as is (raw gfm inside an HTML table is lost,
  -- and the Str writer escapes it beyond readability). We escape what breaks the markup.
  local text = ("[💬 " .. who .. ": " .. c.text .. "]")
    :gsub("<", "&lt;")
    :gsub(">", "&gt;")
    :gsub("|", "&#124;")
  return pandoc.RawInline("html", text)
end

-- ids of all comment-ends inside (Word nests the ends of overlapping comments)
local function end_ids(el, acc)
  table.insert(acc, comment_id(el))
  for _, child in ipairs(el.content) do
    if is_end(child) then
      end_ids(child, acc)
    end
  end
  return acc
end

-- pass 1: collect comment texts and remove them from the flow
local collect = {
  Span = function(el)
    if el.classes:includes("comment-start") then
      seq = seq + 1
      local a = el.attributes
      comments[comment_id(el)] = {
        seq = seq,
        author = a["author"] or "?",
        date = (a["date"] or ""):sub(1, 10),
        text = one_line(pandoc.utils.stringify(el.content)),
      }
      return {}
    end
  end,
}

-- pass 2: replace each run of adjacent comment-ends with notes, in order of appearance.
-- topdown: the outer comment-end must be visited before the nested ones
local place = {
  traverse = "topdown",
  Inlines = function(inlines)
    local out = pandoc.List()
    local i = 1
    while i <= #inlines do
      if is_end(inlines[i]) then
        local ids = {}
        while i <= #inlines and is_end(inlines[i]) do
          end_ids(inlines[i], ids)
          i = i + 1
        end
        local group = {}
        for _, id in ipairs(ids) do
          if comments[id] then
            table.insert(group, comments[id])
          end
        end
        table.sort(group, function(a, b)
          return a.seq < b.seq
        end)
        for _, c in ipairs(group) do
          out:insert(pandoc.Space())
          out:insert(render(c))
        end
      else
        out:insert(inlines[i])
        i = i + 1
      end
    end
    return out
  end,
}

return { collect, place }

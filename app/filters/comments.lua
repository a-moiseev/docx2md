-- Комментарии рецензентов: вместо HTML-спанов pandoc
--   <span class="comment-start" ...>текст</span>якорь<span class="comment-end"></span>
-- вставляем после якоря читаемую пометку: якорь [💬 Автор, 2026-02-18: текст]

local comments = {}
local seq = 0

-- только ASCII-пробелы: %s в Lua считает пробелом байт 0xA0 и ломает UTF-8 (Р = D0 A0)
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
  -- raw html: его выводят как есть и gfm, и HTML-таблицы (raw gfm в HTML-таблице теряется,
  -- а Str writer экранирует до нечитаемости). Сами экранируем то, что ломает разметку.
  local text = ("[💬 " .. who .. ": " .. c.text .. "]")
    :gsub("<", "&lt;")
    :gsub(">", "&gt;")
    :gsub("|", "&#124;")
  return pandoc.RawInline("html", text)
end

-- id всех comment-end внутри (Word вкладывает концы одновременных комментариев друг в друга)
local function end_ids(el, acc)
  table.insert(acc, comment_id(el))
  for _, child in ipairs(el.content) do
    if is_end(child) then
      end_ids(child, acc)
    end
  end
  return acc
end

-- 1-й проход: собрать тексты комментариев и убрать их из потока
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

-- 2-й проход: группу подряд идущих comment-end заменить пометками в порядке появления.
-- topdown: внешний comment-end должен попасть сюда раньше вложенных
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

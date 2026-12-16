-- Removes formatting the agent does not need and that costs tokens:
--   * table column widths and alignment (<colgroup>, style="width…", style="text-align…");
--   * <p> around a single paragraph in a cell;
--   * image sizes (<img … style="width:4.7in…"> → ![](media/image1.png));
--   * single-column frame tables with one filled cell: only the content is kept;
--   * empty lists (Word auto-numbering in cells with no text) and empty headings;
--   * an empty table header: Word does not mark the header row and pandoc writes `|  |  |`;
--     the first row becomes the header.
-- Without widths pandoc writes a simple table as a markdown table; a complex one (a list in
-- a cell, merged cells) is still HTML, but without styling.

-- blank: no text, no images, no raw html (reviewer comments, highlights)
local function blank(blocks)
  local found = false
  local mark = function()
    found = true
  end
  pandoc.Blocks(blocks):walk({ Image = mark, RawInline = mark, RawBlock = mark, Note = mark })
  -- ASCII whitespace only: Lua's %s treats byte 0xA0 as a space and breaks UTF-8
  return not found and pandoc.utils.stringify(blocks):match("^[ \t\r\n]*$") ~= nil
end

local function map(list, fn)
  local out = {}
  for i, x in ipairs(list) do
    out[i] = fn(x)
  end
  return out
end

local function clean_cell(cell)
  cell.alignment = pandoc.AlignDefault
  if #cell.contents == 1 and cell.contents[1].t == "Para" then
    cell.contents = { pandoc.Plain(cell.contents[1].content) }
  end
  return cell
end

local function clean_row(row)
  row.cells = map(row.cells, clean_cell)
  return row
end

local function all_cells(tbl)
  local cells = {}
  local function add(rows)
    for _, row in ipairs(rows) do
      for _, cell in ipairs(row.cells) do
        table.insert(cells, cell)
      end
    end
  end
  add(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do
    add(body.head)
    add(body.body)
  end
  add(tbl.foot.rows)
  return cells
end

local function head_blank(head)
  for _, row in ipairs(head.rows) do
    for _, cell in ipairs(row.cells) do
      if not blank(cell.contents) then
        return false
      end
    end
  end
  return true
end

function Table(tbl)
  if #tbl.colspecs == 1 then
    local filled = {}
    for _, cell in ipairs(all_cells(tbl)) do
      if not blank(cell.contents) then
        table.insert(filled, cell)
      end
    end
    if #filled <= 1 then
      local out = pandoc.Blocks(filled[1] and filled[1].contents or {})
      out:extend(tbl.caption.long)
      return out
    end
  end

  tbl.attr = pandoc.Attr()
  local body = tbl.bodies[1]
  if body and #body.body > 1 and head_blank(tbl.head) then
    local head = tbl.head
    head.rows = { body.body[1] }
    tbl.head = head
    body.body = { table.unpack(body.body, 2) }
    local bodies = tbl.bodies
    bodies[1] = body
    tbl.bodies = bodies
  end
  tbl.colspecs = map(tbl.colspecs, function()
    return { pandoc.AlignDefault, pandoc.ColWidthDefault }
  end)
  local head = tbl.head
  head.rows = map(head.rows, clean_row)
  tbl.head = head
  tbl.bodies = map(tbl.bodies, function(body)
    body.head = map(body.head, clean_row)
    body.body = map(body.body, clean_row)
    return body
  end)
  local foot = tbl.foot
  foot.rows = map(foot.rows, clean_row)
  tbl.foot = foot
  return tbl
end

function Image(img)
  img.attr = pandoc.Attr()
  return img
end

local function drop_if_empty(list)
  for _, item in ipairs(list.content) do
    if not blank(item) then
      return nil
    end
  end
  return {}
end

function Header(h)
  if blank({ pandoc.Plain(h.content) }) then
    return {}
  end
end

BulletList = drop_if_empty
OrderedList = drop_if_empty

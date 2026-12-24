"""Language packs. Each module exposes LANGUAGE, EXTENSIONS, SPEC and discover(src, path)."""
from . import (c, cpp, csharp, dart, go, groovy, java, javascript, kotlin, lua, perl, php, powershell,
               ruby, rust, scala)

LANGS = {'c': c, 'cpp': cpp, 'csharp': csharp, 'dart': dart, 'go': go, 'groovy': groovy, 'java': java,
         'javascript': javascript, 'kotlin': kotlin, 'lua': lua, 'perl': perl, 'php': php,
         'powershell': powershell, 'ruby': ruby, 'rust': rust, 'scala': scala}

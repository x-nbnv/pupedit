use std::collections::{BTreeMap, BTreeSet};
use std::fs::File;
use std::io::{self, Write};
use walkdir::WalkDir;
use syn::{Item, ItemImpl, ImplItem};

fn main() -> io::Result<()> {
    // Path to your rust-src library
    let std_src_path = r"C:\Users\ifree\.rustup\toolchains\stable-x86_64-pc-windows-msvc\lib\rustlib\src\rust\library\std\src";

    let mut types_methods: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    let mut entries: BTreeSet<String> = BTreeSet::new();

    // Walk all .rs files in std
    for entry in WalkDir::new(std_src_path)
        .into_iter()
        .filter_map(|e| e.ok())
        .filter(|e| e.path().extension().map(|ext| ext == "rs").unwrap_or(false))
    {
        let content = std::fs::read_to_string(entry.path()).unwrap_or_default();
        let file = syn::parse_file(&content);
        if let Ok(ast) = file {
            for item in ast.items {
                match item {
                    syn::Item::Struct(s) => {
                        let name = s.ident.to_string();
                        types_methods.entry(name.clone()).or_default();
                        entries.insert(name);
                    }
                    syn::Item::Enum(e) => {
                        let name = e.ident.to_string();
                        types_methods.entry(name.clone()).or_default();
                        entries.insert(name);
                    }
                    syn::Item::Trait(t) => {
                        let name = t.ident.to_string();
                        types_methods.entry(name.clone()).or_default();
                        entries.insert(name);
                    }
                    syn::Item::Impl(ItemImpl { self_ty, items, .. }) => {
                        // Extract type name from impl
                        if let syn::Type::Path(p) = *self_ty {
                            if let Some(ident) = p.path.segments.last() {
                                let type_name = ident.ident.to_string();
                                let method_set = types_methods.entry(type_name.clone()).or_default();
                                for impl_item in items {
                                    if let ImplItem::Fn(m) = impl_item {
                                        method_set.insert(m.sig.ident.to_string());
                                    }
                                }
                            }
                        }
                    }
                    _ => {}
                }
            }
        }
    }

    // Merge types and methods into entries
    for (ty, methods) in &types_methods {
        for m in methods {
            entries.insert(format!("{}.{}", ty, m));
        }
    }

    // Add Rust keywords
    let rust_keywords = [
        "as","break","const","continue","crate","else","enum","extern","false","fn","for","if","impl","in",
        "let","loop","match","mod","move","mut","pub","ref","return","self","Self","static","struct","super",
        "trait","true","type","unsafe","use","where","while","dyn","async","await","abstract","become","box",
        "do","final","macro","override","priv","typeof","unsized","virtual","yield","try"
    ];
    for &kw in &rust_keywords { entries.insert(kw.to_string()); }

    // Add built-in types
    let builtin_types = ["Vec","Option","Result","String","str","i32","f32","bool","char","usize","isize"];
    for t in &builtin_types { entries.insert(t.to_string()); }

    // Add built-in macros
    let builtin_macros = ["println!", "format!", "dbg!", "todo!", "unimplemented!", "vec!", "write!", "writeln!"];
    for m in &builtin_macros { entries.insert(m.to_string()); }

    // Write to rs.paw
    let mut file = File::create("rs.paw")?;
    for entry in &entries {  // iterate by reference to avoid move
        writeln!(file, "{}", entry)?;
    }

    println!("Generated rs.paw with {} entries.", entries.len());
    Ok(())
}

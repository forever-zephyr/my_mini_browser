"""Keep composed Blobs alive and translate nested byte ranges in the runner copy."""


def replace(code, old, new):
    if code.count(old) != 1:
        raise ValueError("Review the pinned Blob registry at " + old[:80])
    return code.replace(old, new)


def prepare(root):
    name = "content/renderer/BlobRegistryImpl.cpp"
    path = root / name
    code = path.read_bytes().decode("latin1").replace("\r\n", "\n")
    # The child receiver owns the registered bytes. A local Remote goes away
    # at the end of the constructor, before a queued read can use the UUID.
    code = replace(code, "    //::mojo::Remote<::blink::mojom::blink::Blob> blob;",
                   "    ::mojo::Remote<::blink::mojom::blink::Blob> source;")
    code = replace(code, """            ::mojo::Remote<::blink::mojom::blink::Blob> blob;
            blob.Bind(std::move(ele->get_blob()->blob));""", """            auto& blob = dataEle->u.blob->source;
            blob.Bind(std::move(ele->get_blob()->blob));""")
    code = replace(code, "        delete ele;", """        switch (ele->tag) {
        case DataElementType::kBytes: delete ele->u.bytes; break;
        case DataElementType::kFile: delete ele->u.file; break;
        case DataElementType::kBlob: delete ele->u.blob; break;
        }
        delete ele;""")

    # A slice only exposes its declared length in the parent. Translate the
    # requested range to the child's coordinates before descending, even if
    # the child is itself a slice. Never consume bytes from adjacent elements
    # in place of missing bytes from the selected child.
    start = code.index("            BlobEntry* blobEntry = BlobEntry::findByUuid(m_elements[i]->u.blob->uuid);")
    end = code.index("\n        }\n\n        if (len == -1", start)
    code = code[:start] + """            const auto* slice = m_elements[i]->u.blob;
            if (slice->length > static_cast<uint64_t>(INT64_MAX - *allSize))
                return -1;
            const int64_t available = static_cast<int64_t>(slice->length);
            *allSize += available;
            if (startIt >= available) {
                startIt -= available;
                continue;
            }
            const int64_t span = available - startIt;
            const int64_t count = len == -1 || span < remaindNeedReadLen ? span : remaindNeedReadLen;
            auto* child = BlobEntry::findByUuid(slice->uuid);
            if (!child || slice->offset > static_cast<uint64_t>(INT64_MAX - startIt - count))
                return -1;
            int64_t childSize = 0;
            const int64_t offset = static_cast<int64_t>(slice->offset) + startIt;
            if (child->read(buffer, offset, count, &childSize) != count)
                return -1;
            startIt = 0;
            allReadedLen += count;
            if (len != -1)
                remaindNeedReadLen -= count;""" + code[end:]
    # After skipping the prefix of one element a read-to-end continues at
    # byte zero of the next. Avoid adding two untrusted lengths to compare.
    code = replace(code, "        *readedLen = elementSize - *startIt;\n        return;",
                   "        *readedLen = elementSize - *startIt;\n        *startIt = 0;\n        return;")
    code = replace(code, "if (*startIt + *remaindNeedReadLen >= elementSize)",
                   "if (*remaindNeedReadLen >= elementSize - *startIt)")
    path.write_bytes(code.encode("latin1"))
    return name

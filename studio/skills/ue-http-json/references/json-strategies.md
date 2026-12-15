# JSON 三种方式 / Three JSON Strategies

UE 5.8.1，API 对 `Runtime/JsonUtilities/Public/JsonObjectConverter.h` 与 `Runtime/Json/Public/Dom/JsonObject.h` 核实。

```csharp
// Build.cs — 两个都要，少一个 FJsonObjectConverter 就用不了
PublicDependencyModuleNames.AddRange(new string[] { "Json", "JsonUtilities" });
```

---

## 选型 / Choosing

```
响应结构固定、字段齐全、能写出 USTRUCT
    → FJsonObjectConverter          (默认选它)
字段可选/动态/字段名非法(如 "3d-model")，写不出 USTRUCT
    → TJsonReader + FJsonObject     (手动取值)
构造请求体，且需要"某字段为空就不发"
    → TJsonWriter                   (手动构造)
```

---

## 1. FJsonObjectConverter — 反射映射

```cpp
#include "JsonObjectConverter.h"

USTRUCT()
struct FUserProfile
{
    GENERATED_BODY()

    UPROPERTY() FString  Name;
    UPROPERTY() int32    Level = 0;
    UPROPERTY() TArray<FString> Tags;
};
```

### 反序列化 / Deserialize

```cpp
FUserProfile Profile;
FText FailReason;

// 5.8 签名多了 bStrictMode 和 OutFailReason（JsonObjectConverter.h:313）
const bool bOk = FJsonObjectConverter::JsonObjectStringToUStruct(
    ResponseBody,
    &Profile,
    /*CheckFlags=*/0,
    /*SkipFlags=*/0,
    /*bStrictMode=*/false,
    &FailReason);

if (!bOk)
{
    UE_LOG(LogTemp, Error, TEXT("JSON parse failed: %s"), *FailReason.ToString());
}
```

**一定要接 `OutFailReason`。** 不接的话解析失败只返回 false，你不知道是哪个字段炸的。
Always pass `OutFailReason` — without it a failure is just `false` with no field name.

`bStrictMode = true` 会让「JSON 里有 struct 里没有的字段」也算失败。对接第三方 API 时**保持 false**，
否则对方加个字段你就崩。

### 序列化 / Serialize

```cpp
FString OutJson;
FJsonObjectConverter::UStructToJsonObjectString(Profile, OutJson);
// 默认 bPrettyPrint = true（JsonObjectConverter.h:156），发请求时通常想要 false
FJsonObjectConverter::UStructToJsonObjectString(
    Profile, OutJson, 0, 0, /*Indent=*/0, nullptr, /*bPrettyPrint=*/false);
```

### 字段名匹配规则 / Field-name matching

| 服务端字段 | UPROPERTY 名 | 能否映射 |
|---|---|---|
| `name` | `Name` | ✅ 大小写不敏感 |
| `Name` | `name` | ✅ |
| `created_at` | `CreatedAt` | ❌ **不会**自动转驼峰 |
| `created_at` | `created_at` | ✅ |
| `3d-model` | 任何 | ❌ C++ 标识符不合法，只能用 TJsonReader |

`snake_case` → `PascalCase` **不会**自动转换。转换器有 `StandardizeCase`（`JsonObjectConverter.h:63`）
但那是给 UE 自己的命名规范用的，不解决下划线。服务端返回下划线时，要么 UPROPERTY 也写下划线
（能编译，只是不符合项目命名规范），要么改用 `TJsonReader`。

---

## 2. TJsonReader + FJsonObject — 手动取值

字段可选、结构动态、或字段名写不成 C++ 标识符时用它。

```cpp
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Dom/JsonObject.h"

TSharedPtr<FJsonObject> Root;
TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(ResponseBody);

if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
{
    return;
}
```

### 永远用 Try 系列 / Always use the Try* variants

```cpp
// ❌ 字段缺失时行为不可靠，且不告诉你缺了谁
FString Name = Root->GetStringField(TEXT("name"));

// ✅ 缺字段就走默认值分支
FString Name;
if (!Root->TryGetStringField(TEXT("name"), Name))
{
    Name = TEXT("Unknown");
}

int32 Level = 0;
Root->TryGetNumberField(TEXT("level"), Level);
```

5.8 里这些方法都接 `FStringView`（`JsonObject.h:411/444/450/504`），传 `TEXT("...")` 字面量即可，不会有临时 FString 开销。

### 嵌套与数组 / Nested objects and arrays

```cpp
// 嵌套对象
const TSharedPtr<FJsonObject>* Nested = nullptr;
if (Root->TryGetObjectField(TEXT("data"), Nested) && Nested)
{
    FString Inner;
    (*Nested)->TryGetStringField(TEXT("id"), Inner);
}

// 数组
const TArray<TSharedPtr<FJsonValue>>* Items = nullptr;
if (Root->TryGetArrayField(TEXT("items"), Items))
{
    for (const TSharedPtr<FJsonValue>& Item : *Items)
    {
        const TSharedPtr<FJsonObject>& Obj = Item->AsObject();
        if (Obj.IsValid())
        {
            FString Id;
            Obj->TryGetStringField(TEXT("id"), Id);
        }
    }
}
```

`TryGetObjectField` 的 out 参数是 `const TSharedPtr<FJsonObject>*&`（指针的引用），不是 `TSharedPtr&` —— 写错编译不过。

---

## 3. TJsonWriter — 条件构造请求体

需要「值为空/为默认值时整个字段不发送」时用它。`FJsonObjectConverter` 做不到这个 —— 它会把
空字符串序列化成 `""`，很多 API 会因此报参数错误。

```cpp
#include "Serialization/JsonWriter.h"

FString OutJson;
TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&OutJson);

Writer->WriteObjectStart();
Writer->WriteValue(TEXT("model"), TEXT("gpt-4"));

// 条件字段：空就不写
if (!SystemPrompt.IsEmpty())
{
    Writer->WriteValue(TEXT("system"), SystemPrompt);
}
if (Temperature >= 0.f)
{
    Writer->WriteValue(TEXT("temperature"), Temperature);
}

// 嵌套数组
Writer->WriteArrayStart(TEXT("messages"));
for (const FChatMessage& Msg : History)
{
    Writer->WriteObjectStart();
    Writer->WriteValue(TEXT("role"),    Msg.Role);
    Writer->WriteValue(TEXT("content"), Msg.Content);
    Writer->WriteObjectEnd();
}
Writer->WriteArrayEnd();

Writer->WriteObjectEnd();
Writer->Close();   // ❗ 不 Close，OutJson 可能不完整
```

**`Writer->Close()` 必须调用。** 忘记调用会得到被截断的 JSON，而且没有任何报错。
Forgetting `Close()` silently yields truncated JSON.

### 跳过约定 / Skip conventions

课程原文用的哨兵值约定，抄进项目时建议明确写在注释里：

| 类型 | 跳过条件 |
|---|---|
| `FString` | `IsEmpty()` |
| `int32` | `== -1` |
| `float` | `< 0.f` |
| `bool` | 永远写（false 和"没传"语义不同） |

哨兵值方案的问题是 `-1` 本身可能是合法值。更稳的做法是用 `TOptional<T>` 成员，判 `IsSet()`。
Sentinel values break when `-1` is legitimate — prefer `TOptional<T>` and test `IsSet()`.

---

## 4. 数字精度陷阱 / Number precision

JSON 数字在 UE 里统一按 `double` 解析。`int64` 超过 2^53 会**静默丢精度** ——
雪花 ID、时间戳（纳秒）、大额货币都会中招。

JSON numbers are parsed as `double`; `int64` beyond 2^53 loses precision silently.

```cpp
// ❌ 大 ID 会被改写
UPROPERTY() int64 SnowflakeId;

// ✅ 让服务端用字符串传，或自己按字符串收
UPROPERTY() FString SnowflakeId;
```

对接后端时**优先要求大整数以字符串传输**。这是跨语言 JSON 的通病，不是 UE 的问题。

---

## 5. 检查清单 / Checklist

- [ ] `Build.cs` 里 `Json` **和** `JsonUtilities` 都有
- [ ] `JsonObjectStringToUStruct` 接了 `OutFailReason`
- [ ] 对接第三方 API 时 `bStrictMode = false`
- [ ] 发请求时 `bPrettyPrint = false`
- [ ] 取字段一律用 `TryGet*`，不用 `Get*`
- [ ] `TJsonWriter` 结尾调了 `Close()`
- [ ] 大整数（ID/时间戳）走 `FString`，不走 `int64`
- [ ] `snake_case` 字段确认过映射方式
